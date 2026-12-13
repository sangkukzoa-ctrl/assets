package com.twobornot.imageorder;

/** Pure-Java decisions shared by the Android picker and the regression tests. */
final class PickerDecision {
    private PickerDecision() {}
    enum PhotoAccess { FULL, PARTIAL, DENIED }
    static PhotoAccess photoAccess(int api, boolean legacyGranted, boolean imagesGranted, boolean selectedGranted) {
        if(api<33)return legacyGranted?PhotoAccess.FULL:PhotoAccess.DENIED;
        if(imagesGranted)return PhotoAccess.FULL;
        if(api>=34 && selectedGranted)return PhotoAccess.PARTIAL;
        return PhotoAccess.DENIED;
    }
    /** AOSP restricted picker aliases are not original-name MediaStore item URIs. */
    static boolean isPickerAlias(String scheme,String authority,String firstSegment){
        if(!"content".equals(scheme)||authority==null||firstSegment==null)return false;
        return ("media".equals(authority)||authority.matches("[0-9]+@media"))&&
            firstSegment.startsWith("picker");
    }
    static boolean supportsPhotoPicker(int api, int extension) {
        return api>=33 || (api>=30 && extension>=2);
    }
    static boolean supportsOrderedPicker(int api, int extension) {
        return api>=35 || (api>=30 && extension>=12);
    }
    static boolean trustNativeOrder(boolean orderedContract, int count) {
        return count==1 || (orderedContract && count>0);
    }
    static boolean needsCombine(int imageCount, boolean allowsMultiple) {
        return !allowsMultiple && imageCount>1;
    }
}
