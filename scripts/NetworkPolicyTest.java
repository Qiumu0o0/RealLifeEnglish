package com.qiumu.reallifeenglish;

public class NetworkPolicyTest {
    private static void check(boolean value) { if (!value) throw new AssertionError(); }
    public static void main(String[] args) {
        check(NetworkPolicy.allowsEmbeddedImage("data:image/jpeg;base64,/9j/", false));
        check(NetworkPolicy.allowsEmbeddedImage("data:image/png;base64,iVBORw0KGgo=", false));
        check(!NetworkPolicy.allowsEmbeddedImage("data:image/jpeg;base64,/9j/", true));
        check(!NetworkPolicy.allowsEmbeddedImage("data:text/html;base64,PHNjcmlwdD4=", false));
        check(!NetworkPolicy.allowsEmbeddedImage("data:image/svg+xml;base64,PHN2Zz4=", false));
        check(!NetworkPolicy.allowsEmbeddedImage("https://example.com/image.jpg", false));
        check(!NetworkPolicy.allowsEmbeddedImage(null, false));
        check(NetworkPolicy.allowsBundledImage("images/apples.jpg"));
        check(NetworkPolicy.allowsBundledImage("images/vocabulary/b3dc5afe79f7c887e454.jpg"));
        check(NetworkPolicy.allowsBundledImage("images/vocabulary/twemoji-lotion-bottle.png"));
        check(!NetworkPolicy.allowsBundledImage("images/../index.html"));
        check(!NetworkPolicy.allowsBundledImage("/images/apples.jpg"));
        check(!NetworkPolicy.allowsBundledImage("https://example.com/images/apple.jpg"));
        check(!NetworkPolicy.allowsBundledImage(null));
        String host = "zlcgkmjlswfkfjzlbknk.supabase.co";
        check(NetworkPolicy.allowsCloud("https", host, -1, "/auth/v1/token"));
        check(NetworkPolicy.allowsCloud("https", host, 443, "/rest/v1/rpc/sync_progress"));
        check(!NetworkPolicy.allowsCloud("http", host, -1, "/auth/v1/token"));
        check(!NetworkPolicy.allowsCloud("https", host + ".evil.test", -1, "/auth/v1/token"));
        check(!NetworkPolicy.allowsCloud("https", "other.supabase.co", -1, "/auth/v1/token"));
        check(!NetworkPolicy.allowsCloud("https", host, 444, "/auth/v1/token"));
        check(!NetworkPolicy.allowsCloud("https", host, -1, "/storage/v1/object"));
        check(!NetworkPolicy.allowsCloud(null, null, -1, null));
        check(NetworkPolicy.allowsExternalColes("https", "www.coles.com.au", -1));
        check(NetworkPolicy.allowsExternalColes("https", "www.coles.com.au", 443));
        check(!NetworkPolicy.allowsExternalColes("http", "www.coles.com.au", -1));
        check(!NetworkPolicy.allowsExternalColes("https", "coles.com.au.evil.test", -1));
        check(!NetworkPolicy.allowsExternalColes("https", "www.coles.com.au", 444));
        check(NetworkPolicy.allowsImageSource("https", "commons.wikimedia.org", -1, "/wiki/File:Apple.jpg"));
        check(NetworkPolicy.allowsImageSource("https", "creativecommons.org", 443, "/licenses/by-sa/4.0/"));
        check(!NetworkPolicy.allowsImageSource("http", "commons.wikimedia.org", -1, "/wiki/File:Apple.jpg"));
        check(!NetworkPolicy.allowsImageSource("https", "commons.wikimedia.org.evil.test", -1, "/wiki/File:Apple.jpg"));
        check(!NetworkPolicy.allowsImageSource("https", "commons.wikimedia.org", -1, "/wiki/Main_Page"));
        check(!NetworkPolicy.allowsImageSource("https", "creativecommons.org", 444, "/licenses/by/4.0/"));
        System.out.println("Cloud API and external Coles HTTPS allowlists: OK");
    }
}
