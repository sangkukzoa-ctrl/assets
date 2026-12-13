package com.twobornot.imageorder;

import android.Manifest;
import android.app.Activity;
import android.content.*;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.util.LruCache;
import android.util.Size;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;

/**
 * Single direct media gallery for both launcher and external upload picker requests.
 * The ONLY sequence source is a user's taps in this Activity, not MediaStore sorting.
 */
public final class NativeGalleryActivity extends Activity {
    static final String EXTRA_MAX_SELECTION="com.twobornot.imageorder.MAX_SELECTION";
    static final String EXTRA_ORDER_VERIFIED="com.twobornot.imageorder.ORDER_VERIFIED";
    static final String EXTRA_ACCEPTED_MIME="com.twobornot.imageorder.ACCEPTED_MIME";
    static final String EXTRA_MIME_TYPES="com.twobornot.imageorder.MIME_TYPES";
    private static final int PERMISSION=27, FALLBACK=28;
    private static final int NAVY=0xff0e1218, BLUE=0xff73c2f7, CARD=0xff20262e;
    private final ArrayList<Photo> photos=new ArrayList<>();
    private final ArrayList<Photo> displayed=new ArrayList<>();
    private final LinkedHashMap<String,Uri> ordered=new LinkedHashMap<>();
    private final LinkedHashMap<String,ArrayList<Photo>> albums=new LinkedHashMap<>();
    private String activeAlbum=null;
    private boolean albumsTab=true;
    private int maxSelection=100;
    private String acceptedMime="image/*";
    private String[] acceptedMimeTypes=null;
    private boolean launchedFromHome=false;
    private boolean fallbackOrderedSelectionRequested=false;
    // Prevent a second permission request/picker when Android recreates us mid-fallback.
    private boolean fallbackPickerPending=false;
    private boolean permissionRequested=false, permissionRequestPending=false, resumedOnce=false;
    private boolean importedMode=false, galleryLoading=false, deliveryPending=false;
    private int loadGeneration=0;
    private TextView permissionAction;
    private GridView grid;
    private BaseAdapter adapter;
    private TextView heading, confirm, photosTab, albumsTabView, hint;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService thumbs=Executors.newFixedThreadPool(3);
    private final ExecutorService images=Executors.newSingleThreadExecutor();
    private final LruCache<String,Bitmap> cache=new LruCache<String,Bitmap>(16*1024*1024) {
        @Override protected int sizeOf(String key,Bitmap bitmap){return bitmap.getByteCount();}
    };
    private final Set<String> pending=Collections.synchronizedSet(new HashSet<>());

    private static final class Photo {
        final String key, album, name, mime;
        final Uri uri;
        Photo(String key,String album,String name,String mime,Uri uri){
            this.key=key;this.album=album;this.name=name;this.mime=mime;this.uri=uri;
        }
    }
    private boolean ko(){return Locale.getDefault().getLanguage().equals("ko");}
    private String t(String kr,String en){return ko()?kr:en;}
    private int dp(int n){return (int)(n*getResources().getDisplayMetrics().density+0.5f);}
    private TextView text(String s,int size,int color,boolean weight){
        TextView v=new TextView(this);v.setText(s);v.setTextSize(size);v.setTextColor(color);
        if(weight)v.setTypeface(null,1);return v;
    }
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        Intent incoming=getIntent();
        String action=incoming.getAction();
        boolean externalGet=Intent.ACTION_GET_CONTENT.equals(action);
        boolean externalPick=Intent.ACTION_PICK.equals(action);
        int preferredLimit=incoming.getIntExtra(EXTRA_MAX_SELECTION,100);
        if(externalPick || (externalGet && !incoming.getBooleanExtra(Intent.EXTRA_ALLOW_MULTIPLE,false)))preferredLimit=1;
        maxSelection=Math.max(1,Math.min(200,preferredLimit));
        acceptedMime=incoming.getStringExtra(EXTRA_ACCEPTED_MIME);
        if(acceptedMime==null && externalGet)acceptedMime=incoming.getType();
        if(acceptedMime==null && externalPick && incoming.getType()!=null
                && incoming.getType().startsWith("image/"))acceptedMime=incoming.getType();
        if(acceptedMime==null)acceptedMime="image/*";
        acceptedMimeTypes=incoming.getStringArrayExtra(EXTRA_MIME_TYPES);
        if(acceptedMimeTypes==null && externalGet)acceptedMimeTypes=incoming.getStringArrayExtra(Intent.EXTRA_MIME_TYPES);
        launchedFromHome=Intent.ACTION_MAIN.equals(action);
        getWindow().setStatusBarColor(NAVY);getWindow().setNavigationBarColor(NAVY);
        makeUi();
        // In imported-photo fallback mode do not reopen the platform picker on rotation.
        // In normal mode reload MediaStore without losing the restored LinkedHashMap order.
        boolean restoredImported=restorePickerState(b);
        importedMode=restoredImported;
        if(!restoredImported && !fallbackPickerPending && !permissionRequestPending){
            if(hasPermission())reload();
            else if(!permissionRequested)askPermission();
            else showPermissionRequired();
        } else if(fallbackPickerPending || permissionRequestPending){
            hint.setText(t("사진 접근을 기다리는 중…","Waiting for photo access…"));
            updateAccessAction();
        }
    }
    @Override protected void onResume(){
        super.onResume();
        if(!resumedOnce){resumedOnce=true;return;}
        if(importedMode||fallbackPickerPending||permissionRequestPending||deliveryPending)return;
        // Android 14+ partial grants may change without changing the permission bit.
        // Re-query on every return instead of reusing an old MediaStore snapshot.
        if(hasPermission())reload();else showPermissionRequired();
    }

    // Keep original URI order across rotation, multi-window resize and Activity recreation.
    // Only compact selection data is saved; the complete MediaStore gallery is re-queried.
    private static final String STATE_KEYS="imageorder.state.keys";
    private static final String STATE_URIS="imageorder.state.uris";
    private static final String STATE_ALBUM_TAB="imageorder.state.albumTab";
    private static final String STATE_ALBUM="imageorder.state.album";
    private static final String STATE_FALLBACK_ORDERED="imageorder.state.fallbackOrdered";
    private static final String STATE_FALLBACK_PENDING="imageorder.state.fallbackPending";
    private static final String STATE_IMPORTED="imageorder.state.imported";
    private static final String STATE_PERMISSION_REQUESTED="imageorder.state.permissionRequested";
    private static final String STATE_PERMISSION_PENDING="imageorder.state.permissionPending";

    @Override protected void onSaveInstanceState(Bundle state){
        ArrayList<String> keys=new ArrayList<>(ordered.keySet());
        ArrayList<String> uriTexts=new ArrayList<>(keys.size());
        for(String key:keys)uriTexts.add(ordered.get(key).toString());
        state.putStringArrayList(STATE_KEYS,keys);
        state.putStringArrayList(STATE_URIS,uriTexts);
        state.putBoolean(STATE_ALBUM_TAB,albumsTab);
        state.putString(STATE_ALBUM,activeAlbum);
        state.putBoolean(STATE_FALLBACK_ORDERED,fallbackOrderedSelectionRequested);
        state.putBoolean(STATE_FALLBACK_PENDING,fallbackPickerPending);
        state.putBoolean(STATE_PERMISSION_REQUESTED,permissionRequested);
        state.putBoolean(STATE_PERMISSION_PENDING,permissionRequestPending);
        ArrayList<String> imports=new ArrayList<>();
        for(Photo photo:photos){
            if(!photo.key.startsWith("fallback:"))continue;
            imports.add(photo.key);
            imports.add(photo.album);
            imports.add(photo.name);
            imports.add(photo.mime);
            imports.add(photo.uri.toString());
        }
        state.putStringArrayList(STATE_IMPORTED,imports);
        super.onSaveInstanceState(state);
    }

    /**
     * Restore only verified tap order and small imported-picker metadata.
     * Normal gallery contents are fetched afresh from MediaStore.
     */
    private boolean restorePickerState(Bundle state){
        if(state==null)return false;
        ArrayList<String> keys=state.getStringArrayList(STATE_KEYS);
        ArrayList<String> uriTexts=state.getStringArrayList(STATE_URIS);
        if(keys!=null && uriTexts!=null && keys.size()==uriTexts.size()){
            for(int i=0;i<keys.size() && ordered.size()<maxSelection;i++){
                String key=keys.get(i),value=uriTexts.get(i);
                if(key!=null && !key.isEmpty() && value!=null && !value.isEmpty()
                        && !ordered.containsKey(key))
                    ordered.put(key,Uri.parse(value));
            }
        }
        albumsTab=state.getBoolean(STATE_ALBUM_TAB,true);
        activeAlbum=state.getString(STATE_ALBUM);
        fallbackOrderedSelectionRequested=state.getBoolean(STATE_FALLBACK_ORDERED,false);
        fallbackPickerPending=state.getBoolean(STATE_FALLBACK_PENDING,false);
        permissionRequested=state.getBoolean(STATE_PERMISSION_REQUESTED,false);
        permissionRequestPending=state.getBoolean(STATE_PERMISSION_PENDING,false);
        ArrayList<String> imports=state.getStringArrayList(STATE_IMPORTED);
        if(imports==null || imports.isEmpty() || imports.size()%5!=0){
            updateSelection();
            return false;
        }
        for(int i=0;i<imports.size();i+=5){
            if(imports.get(i)==null || imports.get(i+4)==null)continue;
            Photo p=new Photo(imports.get(i),imports.get(i+1),imports.get(i+2),
                imports.get(i+3),Uri.parse(imports.get(i+4)));
            photos.add(p);
            albums.computeIfAbsent(p.album,k->new ArrayList<>()).add(p);
        }
        if(photos.isEmpty())return false;
        renderList();
        hint.setText(t("선택 순서를 유지했습니다","Selection order restored"));
        return true;
    }

    private void makeUi(){
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(NAVY);
        // API 35+ forces edge-to-edge for targetSdk 35: without explicit insets
        // the Done button occupies the system status-bar touch interception region.
        if(Build.VERSION.SDK_INT>=35){
            root.setOnApplyWindowInsetsListener((view,insets)->{
                android.graphics.Insets safe=insets.getInsets(
                    WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());
                view.setPadding(safe.left,safe.top,safe.right,safe.bottom);
                android.util.Log.i("ImageOrderFlow","Applied gallery system insets: "+safe);
                return insets;
            });
        }
        setContentView(root);
        LinearLayout top=new LinearLayout(this);top.setGravity(Gravity.CENTER_VERTICAL);
        top.setPadding(dp(15),dp(14),dp(15),dp(13));root.addView(top);
        TextView back=text("‹",32,0xffffffff,false);back.setGravity(Gravity.CENTER);
        top.addView(back,new LinearLayout.LayoutParams(dp(42),dp(48)));back.setOnClickListener(v->onBackPressed());
        heading=text(t("앨범","Albums"),23,0xffffffff,true);top.addView(heading,new LinearLayout.LayoutParams(0,dp(48),1));
        confirm=text(t("확인","Done"),16,BLUE,true);confirm.setGravity(Gravity.CENTER);
        top.addView(confirm,new LinearLayout.LayoutParams(dp(115),dp(48)));
        confirm.setContentDescription("imageorder.confirm");
        confirm.setOnTouchListener((v,event)->{
            if(event.getActionMasked()==MotionEvent.ACTION_DOWN || event.getActionMasked()==MotionEvent.ACTION_UP)
                android.util.Log.i("ImageOrderFlow","Confirm onTouch action="+event.getActionMasked()
                    +" raw="+event.getRawX()+","+event.getRawY());
            return false;
        });
        confirm.setOnClickListener(v->{
            android.util.Log.i("ImageOrderFlow","Confirm OnClick delivered to NativeGallery");
            finishSelection();
        });
        hint=text(t("사진을 누른 순서대로 1, 2, 3… 번호가 매겨집니다", "Tap photos in order: 1, 2, 3…"),12,0xffbfc6cf,false);
        hint.setPadding(dp(19),0,dp(10),dp(9));root.addView(hint);
        permissionAction=text("",14,BLUE,true);
        permissionAction.setPadding(dp(19),dp(8),dp(19),dp(12));
        permissionAction.setContentDescription("imageorder.photo-access");
        permissionAction.setVisibility(View.GONE);
        permissionAction.setOnClickListener(v->managePhotoAccess());
        root.addView(permissionAction);
        grid=new GridView(this);grid.setNumColumns(3);grid.setVerticalSpacing(dp(7));grid.setHorizontalSpacing(dp(7));
        grid.setPadding(dp(7),dp(7),dp(7),dp(7));grid.setClipToPadding(false);
        root.addView(grid,new LinearLayout.LayoutParams(-1,0,1));
        adapter=new BaseAdapter(){
            @Override public int getCount(){return albumsTab?albums.size():displayed.size();}
            @Override public Object getItem(int p){return albumsTab?new ArrayList<>(albums.keySet()).get(p):displayed.get(p);}
            @Override public long getItemId(int p){return p;}
            @Override public View getView(int p,View reuse,android.view.ViewGroup parent){return tile(p);}
        };grid.setAdapter(adapter);
        grid.setOnItemClickListener((p,v,index,id)->{
            if(galleryLoading||deliveryPending||(!importedMode&&!hasPermission()))return;
            if(albumsTab){
                activeAlbum=new ArrayList<>(albums.keySet()).get(index);albumsTab=false;renderList();
            }else{
                Photo photo=displayed.get(index);
                if(ordered.containsKey(photo.key))ordered.remove(photo.key);
                else if(ordered.size()<maxSelection)ordered.put(photo.key,photo.uri);
                else Toast.makeText(this,t("최대 ","Maximum ")+maxSelection+t("장"," images"),Toast.LENGTH_SHORT).show();
                updateSelection();adapter.notifyDataSetChanged();
                if(maxSelection==1 && ordered.size()==1)finishSelection();
            }
        });
        LinearLayout bottom=new LinearLayout(this);bottom.setGravity(Gravity.CENTER);
        bottom.setPadding(dp(14),dp(8),dp(14),dp(16));bottom.setBackgroundColor(0xff161b22);
        root.addView(bottom);
        photosTab=text(t("사진","Photos"),17,0xffdddddd,true);
        albumsTabView=text(t("앨범","Albums"),17,0xffdddddd,true);
        for(TextView v:new TextView[]{photosTab,albumsTabView}){
            v.setGravity(Gravity.CENTER);bottom.addView(v,new LinearLayout.LayoutParams(0,dp(54),1));
        }
        photosTab.setContentDescription("imageorder.photos");
        photosTab.setOnClickListener(v->{albumsTab=false;activeAlbum=null;renderList();});
        albumsTabView.setContentDescription("imageorder.albums");
        albumsTabView.setOnClickListener(v->{albumsTab=true;activeAlbum=null;renderList();});
        updateSelection();
    }
    @Override public boolean dispatchTouchEvent(MotionEvent event){
        if(confirm!=null && (event.getActionMasked()==MotionEvent.ACTION_DOWN
                || event.getActionMasked()==MotionEvent.ACTION_UP)){
            Rect bounds=new Rect();
            if(confirm.getGlobalVisibleRect(bounds) &&
                bounds.contains((int)event.getRawX(),(int)event.getRawY()))
                android.util.Log.i("ImageOrderFlow","Gallery received touch in confirm bounds action="
                    +event.getActionMasked()+" x="+event.getRawX()+" y="+event.getRawY()
                    +" bounds="+bounds);
        }
        return super.dispatchTouchEvent(event);
    }
    private View tile(int index){
        FrameLayout frame=new FrameLayout(this);frame.setBackgroundColor(CARD);
        frame.setLayoutParams(new AbsListView.LayoutParams(-1,dp(albumsTab?175:122)));
        Photo p;
        String folder="";int count=0;
        if(albumsTab){
            folder=new ArrayList<>(albums.keySet()).get(index);
            ArrayList<Photo> group=albums.get(folder);p=group.get(0);count=group.size();
        }else p=displayed.get(index);
        frame.setContentDescription(albumsTab ? "imageorder.album:"+folder : "imageorder.photo:"+p.name);
        ImageView image=new ImageView(this);image.setScaleType(ImageView.ScaleType.CENTER_CROP);
        image.setBackgroundColor(0xff2b333c);frame.addView(image,new FrameLayout.LayoutParams(-1,-1));
        Bitmap b=cache.get(p.key);
        if(b!=null&&!b.isRecycled())image.setImageBitmap(b);
        else requestThumbnail(p);
        if(albumsTab){
            TextView caption=text(folder+"\n"+count,12,0xffffffff,true);
            caption.setBackgroundColor(0xba10151b);caption.setPadding(dp(7),dp(5),dp(4),dp(6));
            FrameLayout.LayoutParams cp=new FrameLayout.LayoutParams(-1,dp(47),Gravity.BOTTOM);
            frame.addView(caption,cp);
        }else{
            int rank=rankOf(p.key);
            if(rank>0){
                TextView badge=text(String.valueOf(rank),17,0xff101621,true);badge.setGravity(Gravity.CENTER);
                android.graphics.drawable.GradientDrawable bg=new android.graphics.drawable.GradientDrawable();
                bg.setColor(BLUE);bg.setCornerRadius(dp(40));badge.setBackground(bg);
                FrameLayout.LayoutParams badgeLp=new FrameLayout.LayoutParams(dp(35),dp(35),Gravity.RIGHT|Gravity.TOP);
                badgeLp.setMargins(dp(4),dp(5),dp(5),dp(4));frame.addView(badge,badgeLp);
            }
        }
        return frame;
    }
    private int rankOf(String key){int rank=0;for(String k:ordered.keySet()){rank++;if(k.equals(key))return rank;}return 0;}
    private void requestThumbnail(Photo photo){
        final int generation=loadGeneration;
        final String pendingKey=generation+":"+photo.key;
        if(!pending.add(pendingKey))return;
        thumbs.execute(()->{
            Bitmap b=null;
            try{
                if(Build.VERSION.SDK_INT>=29) b=getContentResolver().loadThumbnail(photo.uri,new Size(280,280),null);
                else{
                    BitmapFactory.Options opts=new BitmapFactory.Options();opts.inSampleSize=4;
                    try(InputStream in=getContentResolver().openInputStream(photo.uri)){
                        if(in!=null)b=BitmapFactory.decodeStream(in,null,opts);
                    }
                }
            }catch(Exception ignored){}
            Bitmap result=b;
            ui.post(()->{
                pending.remove(pendingKey);
                if(generation!=loadGeneration||isFinishing()||isDestroyed()){
                    if(result!=null)result.recycle();
                    return;
                }
                if(result!=null)cache.put(photo.key,result);
                if(adapter!=null)adapter.notifyDataSetChanged();
            });
        });
    }
    private void updateSelection(){
        if(confirm!=null)confirm.setText(t("확인 ","Done ")+ordered.size());
        if(photosTab!=null)photosTab.setTextColor(albumsTab?0xffb3b3b3:BLUE);
        if(albumsTabView!=null)albumsTabView.setTextColor(albumsTab?BLUE:0xffb3b3b3);
    }
    private void renderList(){
        displayed.clear();
        if(!albumsTab){
            if(activeAlbum!=null)displayed.addAll(albums.getOrDefault(activeAlbum,new ArrayList<>()));
            else displayed.addAll(photos);
        }
        heading.setText(albumsTab?t("앨범","Albums"):(activeAlbum==null?t("사진","Photos"):activeAlbum));
        updateSelection();adapter.notifyDataSetChanged();grid.setSelection(0);
    }
    private PickerDecision.PhotoAccess photoAccess(){
        return PickerDecision.photoAccess(Build.VERSION.SDK_INT,
            Build.VERSION.SDK_INT<33&&checkSelfPermission(Manifest.permission.READ_EXTERNAL_STORAGE)==PackageManager.PERMISSION_GRANTED,
            Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.READ_MEDIA_IMAGES)==PackageManager.PERMISSION_GRANTED,
            Build.VERSION.SDK_INT>=34&&checkSelfPermission(Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED)==PackageManager.PERMISSION_GRANTED);
    }
    private boolean hasPermission(){return photoAccess()!=PickerDecision.PhotoAccess.DENIED;}
    private void updateAccessAction(){
        if(permissionAction==null)return;
        PickerDecision.PhotoAccess access=photoAccess();
        boolean show=!importedMode&&!fallbackPickerPending&&!permissionRequestPending
            && access!=PickerDecision.PhotoAccess.FULL;
        permissionAction.setVisibility(show?View.VISIBLE:View.GONE);
        permissionAction.setEnabled(!galleryLoading&&!deliveryPending&&!permissionRequestPending);
        permissionAction.setText(access==PickerDecision.PhotoAccess.PARTIAL
            ?t("접근할 사진 변경","Change accessible photos")
            :t("사진 접근 권한 설정","Allow photo access"));
    }
    private void managePhotoAccess(){
        if(permissionRequestPending||deliveryPending||galleryLoading)return;
        String permission=Build.VERSION.SDK_INT>=33?Manifest.permission.READ_MEDIA_IMAGES:Manifest.permission.READ_EXTERNAL_STORAGE;
        if(photoAccess()==PickerDecision.PhotoAccess.PARTIAL||!permissionRequested
                ||shouldShowRequestPermissionRationale(permission)){
            askPermission();
        }else{
            Intent settings=new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.fromParts("package",getPackageName(),null));
            try{startActivity(settings);}catch(ActivityNotFoundException ex){askPermission();}
        }
    }
    private void askPermission(){
        if(permissionRequestPending)return;
        permissionRequested=true;permissionRequestPending=true;
        updateAccessAction();
        String[] permissions;
        if(Build.VERSION.SDK_INT>=34)permissions=new String[]{Manifest.permission.READ_MEDIA_IMAGES,Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED};
        else if(Build.VERSION.SDK_INT>=33)permissions=new String[]{Manifest.permission.READ_MEDIA_IMAGES};
        else permissions=new String[]{Manifest.permission.READ_EXTERNAL_STORAGE};
        requestPermissions(permissions,PERMISSION);
    }
    @Override public void onRequestPermissionsResult(int req,String[] per,int[] grants){
        super.onRequestPermissionsResult(req,per,grants);
        if(req==PERMISSION){
            permissionRequestPending=false;
            if(hasPermission())reload();
            else if(supportsSystemPhotoPicker())showPermissionRequired();
            else fallbackPicker();
        }
    }
    private void clearVisibleGallery(){
        loadGeneration++;cache.evictAll();
        photos.clear();albums.clear();displayed.clear();
        renderList();
    }
    private void setBusy(boolean loading,boolean delivering){
        galleryLoading=loading;deliveryPending=delivering;
        boolean ready=!loading&&!delivering&&(importedMode||hasPermission());
        grid.setEnabled(ready);confirm.setEnabled(ready);
        updateAccessAction();
    }
    private void showPermissionRequired(){
        int removed=ordered.size();
        ordered.clear();importedMode=false;
        clearVisibleGallery();
        setBusy(false,false);
        hint.setText(t("원본 파일명과 사진을 유지하려면 사진 접근 권한이 필요합니다.",
            "Photo access is needed to preserve original files and names.")+
            (removed>0?t(" 이전 선택이 해제되었습니다."," Previous selection was cleared."):""));
    }
    private static boolean isSystemPickerAlias(Uri uri){
        if(uri==null)return false;
        List<String> parts=uri.getPathSegments();
        return PickerDecision.isPickerAlias(uri.getScheme(),uri.getAuthority(),
            parts.isEmpty()?null:parts.get(0));
    }
    private String readableName(Uri uri){
        if(uri==null||!"content".equals(uri.getScheme())||isSystemPickerAlias(uri))return null;
        try(Cursor c=getContentResolver().query(uri,new String[]{android.provider.OpenableColumns.DISPLAY_NAME},null,null,null)){
            if(c==null||!c.moveToFirst())return null;
            String name=c.getString(0);
            return name==null||name.trim().isEmpty()?null:name;
        }catch(RuntimeException ex){return null;}
    }
    /** Check the currently granted URI, never infer or recover a hidden media ID. */
    private boolean readableSelection(Uri uri){
        try{
            if(readableName(uri)==null||!ImageMimePolicy.accepts(acceptedMime,acceptedMimeTypes,
                    getContentResolver().getType(uri)))return false;
            try(ParcelFileDescriptor fd=getContentResolver().openFileDescriptor(uri,"r")){
                return fd!=null;
            }
        }catch(Exception unavailable){return false;}
    }
    private void reload(){
        if(!hasPermission()){showPermissionRequired();return;}
        importedMode=false;
        clearVisibleGallery();
        final int generation=loadGeneration;
        final LinkedHashMap<String,Uri> previous=new LinkedHashMap<>(ordered);
        setBusy(true,false);
        hint.setText(t("갤러리 불러오는 중…","Loading gallery…"));
        images.execute(()->{
            ArrayList<Photo> list=new ArrayList<>();
            Uri uri=Build.VERSION.SDK_INT>=29?MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL):MediaStore.Images.Media.EXTERNAL_CONTENT_URI;
            String[] cols={MediaStore.Images.Media._ID,MediaStore.Images.Media.DISPLAY_NAME,
                MediaStore.Images.Media.BUCKET_DISPLAY_NAME,MediaStore.Images.Media.MIME_TYPE};
            boolean querySucceeded=false;
            try(Cursor c=getContentResolver().query(uri,cols,null,null,
                MediaStore.Images.Media.DATE_ADDED+" DESC, "+MediaStore.Images.Media._ID+" DESC")){
                if(c!=null){
                    int idIndex=c.getColumnIndexOrThrow(MediaStore.Images.Media._ID);
                    int nm=c.getColumnIndexOrThrow(MediaStore.Images.Media.DISPLAY_NAME);
                    int bucket=c.getColumnIndexOrThrow(MediaStore.Images.Media.BUCKET_DISPLAY_NAME);
                    int mimeColumn=c.getColumnIndexOrThrow(MediaStore.Images.Media.MIME_TYPE);
                    while(c.moveToNext() && list.size()<10000){
                        long id=c.getLong(idIndex);String name=c.getString(nm),folder=c.getString(bucket);
                        String mime=c.getString(mimeColumn);
                        if(!ImageMimePolicy.accepts(acceptedMime,acceptedMimeTypes,mime))continue;
                        if(folder==null||folder.isEmpty())folder=t("기타","Other");
                        list.add(new Photo(String.valueOf(id),folder,name,mime,
                            ContentUris.withAppendedId(uri,id)));
                    }
                    querySucceeded=true;
                }
            }catch(Exception e){android.util.Log.w("ImageOrderStudio","MediaStore query failed");}
            Set<String> unavailable=new HashSet<>();
            for(Map.Entry<String,Uri> entry:previous.entrySet())
                if(!readableSelection(entry.getValue()))unavailable.add(entry.getKey());
            final boolean success=querySucceeded;
            ui.post(()->{
                if(generation!=loadGeneration||isFinishing()||isDestroyed())return;
                if(!hasPermission()){showPermissionRequired();return;}
                for(String key:unavailable)ordered.remove(key);
                photos.clear();photos.addAll(list);albums.clear();
                for(Photo p:photos)albums.computeIfAbsent(p.album,k->new ArrayList<>()).add(p);
                if(activeAlbum!=null&&!albums.containsKey(activeAlbum)){activeAlbum=null;albumsTab=false;}
                setBusy(false,false);
                String status=!success?t("갤러리를 불러오지 못했습니다. 다시 열어주세요.","Could not load gallery. Please reopen it."):
                    photos.isEmpty()?t("접근 가능한 사진이 없습니다.","No accessible photos."):
                    photoAccess()==PickerDecision.PhotoAccess.PARTIAL
                        ?t("허용한 사진만 표시됩니다. 누른 순서대로 첨부합니다.","Only allowed photos are shown. Tap in order.")
                        :t("선택한 순서대로 번호가 매겨집니다","Your taps determine the image order");
                if(!unavailable.isEmpty())status=t("접근할 수 없게 된 사진 ","Unavailable photos removed: ")+
                    unavailable.size()+t("장 제외. 남은 선택을 확인하세요.","; review remaining selection.");
                hint.setText(status);
                renderList();
            });
        });
    }
    /** AOSP ordered picker is available starting API 35 or Android R Extension 12. */
    private static int systemPickerExtension(){
        return Build.VERSION.SDK_INT>=30
            ? android.os.ext.SdkExtensions.getExtensionVersion(Build.VERSION_CODES.R):0;
    }
    static boolean supportsSystemPhotoPicker(){
        return PickerDecision.supportsPhotoPicker(Build.VERSION.SDK_INT,systemPickerExtension());
    }
    static boolean supportsOrderedSystemPicker(){
        return PickerDecision.supportsOrderedPicker(Build.VERSION.SDK_INT,systemPickerExtension());
    }
    /** System picker contract without any Image Order output-file transformation. */
    static Intent newSystemPickerIntent(int maxSelection){
        Intent picker=new Intent(MediaStore.ACTION_PICK_IMAGES);
        picker.setType("image/*");
        int maximum=MediaStore.getPickImagesMaxLimit();
        // Android rejects EXTRA_PICK_IMAGES_MAX=1 (RESULT_CANCELED).
        // Omitting this extra is the platform's required single-image mode.
        if(maxSelection>1 && maximum>1)picker.putExtra(MediaStore.EXTRA_PICK_IMAGES_MAX,
            Math.min(maximum,maxSelection));
        if(maxSelection>1 && supportsOrderedSystemPicker())
            picker.putExtra(MediaStore.EXTRA_PICK_IMAGES_IN_ORDER,true);
        return picker;
    }
    static Intent newLegacyPickerIntent(Context context,int maxSelection,CharSequence title){
        Intent i=new Intent(Intent.ACTION_GET_CONTENT);i.setType("image/*");
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,maxSelection>1);
        Intent chooser=Intent.createChooser(i,title);
        chooser.putExtra(Intent.EXTRA_EXCLUDE_COMPONENTS,new ComponentName[]{
            new ComponentName(context,NativeGalleryActivity.class),
            new ComponentName(context,MainActivity.class)
        });
        return chooser;
    }
    /** Older non-Photo-Picker devices retain the legacy chooser. Modern denied
     * access stays in the native gallery; known picker aliases cannot preserve names. */
    private void fallbackPicker(){
        fallbackOrderedSelectionRequested=false;
        if(supportsSystemPhotoPicker()){showPermissionRequired();return;}
        try{
            fallbackPickerPending=true;
            startActivityForResult(newLegacyPickerIntent(this,maxSelection,t("사진 선택","Select photos")),FALLBACK);
        }catch(Exception ex){
            fallbackPickerPending=false;
            showPermissionRequired();
        }
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(request!=FALLBACK)return;
        fallbackPickerPending=false;
        if(result!=RESULT_OK||data==null){finish();return;}
        ArrayList<Uri> uris=new ArrayList<>();
        if(data.getClipData()!=null){
            for(int i=0;i<data.getClipData().getItemCount();i++)uris.add(data.getClipData().getItemAt(i).getUri());
        }else if(data.getData()!=null)uris.add(data.getData());
        // Android's ordered Photo Picker guarantees ClipData in the user's tap order.
        // If only one image was returned, there is no ordering ambiguity either.
        // Otherwise (legacy picker), keep requiring explicit taps as before.
        ordered.clear();clearVisibleGallery();
        // Reject a whole incompatible batch rather than silently dropping items or
        // fabricating original names for Android's restricted picker aliases.
        ArrayList<Photo> imported=new ArrayList<>();
        boolean valid=!uris.isEmpty()&&uris.size()<=maxSelection;
        Set<Uri> unique=new HashSet<>();
        for(int i=0;valid&&i<uris.size();i++){
            Uri uri=uris.get(i);
            String name=readableName(uri);
            String mime=null;
            try{if(name!=null)mime=getContentResolver().getType(uri);}catch(RuntimeException ignored){}
            if(name==null||!unique.add(uri)||!ImageMimePolicy.accepts(acceptedMime,acceptedMimeTypes,mime)){
                valid=false;break;
            }
            imported.add(new Photo("fallback:"+i,t("선택한 사진","Imported Photos"),name,mime,uri));
        }
        if(!valid){
            importedMode=false;
            android.util.Log.w("ImageOrderFlow","Fallback batch refused: original-name/read/MIME contract not met");
            Toast.makeText(this,t("원본 이름을 확인할 수 없는 사진 또는 지원하지 않는 선택입니다. 사진 접근 권한을 확인하세요.",
                "Original names or selection could not be verified. Check photo access."),Toast.LENGTH_LONG).show();
            if(hasPermission())reload();else showPermissionRequired();
            return;
        }
        importedMode=true;photos.addAll(imported);
        for(Photo p:photos)albums.computeIfAbsent(p.album,k->new ArrayList<>()).add(p);
        setBusy(false,false);
        if(!photos.isEmpty() && (fallbackOrderedSelectionRequested || photos.size()==1)){
            for(Photo photo:photos)ordered.put(photo.key,photo.uri);
            android.util.Log.i("ImageOrderFlow","Readable fallback originals return directly: "
                +photos.size()+" ordered="+fallbackOrderedSelectionRequested);
            finishSelection();
            return;
        }
        albumsTab=false;activeAlbum=null;renderList();
        hint.setText(t("사진을 원하는 순서대로 다시 눌러주세요", "Tap imported photos in the intended order"));
    }
    private void finishSelection(){
        if(galleryLoading||deliveryPending)return;
        android.util.Log.i("ImageOrderFlow","NativeGallery Done: ordered="+ordered.size()+" launcher="+launchedFromHome);
        if(ordered.isEmpty()){
            Toast.makeText(this,t("사진을 순서대로 선택하세요","Select photos in order"),Toast.LENGTH_SHORT).show();return;
        }
        final LinkedHashMap<String,Uri> selection=new LinkedHashMap<>(ordered);
        setBusy(false,true);
        images.execute(()->{
            ArrayList<String> unavailable=new ArrayList<>();
            for(Map.Entry<String,Uri> entry:selection.entrySet())
                if(!readableSelection(entry.getValue()))unavailable.add(entry.getKey());
            ui.post(()->{
                if(isFinishing()||isDestroyed())return;
                setBusy(false,false);
                if(!unavailable.isEmpty()){
                    // No partial attachment. Require confirmation again after review.
                    for(String key:unavailable)ordered.remove(key);
                    photos.removeIf(photo->unavailable.contains(photo.key));
                    albums.clear();
                    for(Photo p:photos)albums.computeIfAbsent(p.album,k->new ArrayList<>()).add(p);
                    cache.evictAll();
                    renderList();
                    hint.setText(t("접근할 수 없는 사진 ","Unavailable photos removed: ")+unavailable.size()
                        +t("장 제외. 남은 사진을 확인 후 다시 첨부하세요.","; review and confirm again."));
                    return;
                }
                deliverSelection(new ArrayList<>(selection.values()));
            });
        });
    }
    private void deliverSelection(ArrayList<Uri> uris){
        try {
            if(launchedFromHome) {
                Intent share=MediaIntentResult.forShare(getContentResolver(),uris);
                startActivity(Intent.createChooser(share,t("원본 이미지 첨부","Attach original images")));
            } else {
                Intent data=MediaIntentResult.forSelection(getContentResolver(),uris);
                data.putExtra(EXTRA_ORDER_VERIFIED,true);
                android.util.Log.i("ImageOrderFlow","NativeGallery returning verified tap order="+uris.size());
                setResult(RESULT_OK,data);
            }
            finish();
        }catch(Exception ex){
            android.util.Log.e("ImageOrderFlow","NativeGallery failed to return ordered originals");
            Toast.makeText(this,t("원본 전달 실패. 다시 선택하세요.","Cannot deliver originals. Please reselect."),Toast.LENGTH_LONG).show();
        }
    }
    @Override public void onBackPressed(){
        if(!albumsTab && activeAlbum!=null){activeAlbum=null;albumsTab=true;renderList();return;}
        super.onBackPressed();
    }
    @Override protected void onDestroy(){loadGeneration++;super.onDestroy();thumbs.shutdownNow();images.shutdownNow();}
}
