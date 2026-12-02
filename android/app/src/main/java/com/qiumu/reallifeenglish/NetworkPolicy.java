package com.qiumu.reallifeenglish;

/** Narrow exception for this project's authentication and progress APIs. */
final class NetworkPolicy {
    static boolean allowsEmbeddedImage(String url, boolean mainFrame) {
        return !mainFrame && url != null && (url.startsWith("data:image/jpeg;base64,")
                || url.startsWith("data:image/png;base64,"));
    }
    static boolean allowsBundledImage(String path) {
        return path != null && (path.matches("images/(?:vocabulary/)?[a-z0-9-]+\\.(?:jpg|png)")
                || path.matches("data/[a-z0-9-]+/images/[a-z0-9-]+\\.jpg"));
    }
    static boolean allowsImageSource(String scheme, String host, int port, String path) {
        if (!"https".equalsIgnoreCase(scheme) || (port != -1 && port != 443) || path == null) return false;
        return ("commons.wikimedia.org".equalsIgnoreCase(host) && path.startsWith("/wiki/File:"))
                || ("creativecommons.org".equalsIgnoreCase(host)
                    && (path.startsWith("/licenses/") || path.startsWith("/publicdomain/")))
                || ("www.gnu.org".equalsIgnoreCase(host) && path.equals("/licenses/old-licenses/fdl-1.2.html"))
                || ("github.com".equalsIgnoreCase(host) && path.startsWith("/twitter/twemoji/"));
    }
    static boolean allowsExternalColes(String scheme, String host, int port) {
        return "https".equalsIgnoreCase(scheme)
                && "www.coles.com.au".equalsIgnoreCase(host)
                && (port == -1 || port == 443);
    }
    static boolean allowsCloud(String scheme, String host, int port, String path) {
        return "https".equalsIgnoreCase(scheme)
                && "zlcgkmjlswfkfjzlbknk.supabase.co".equalsIgnoreCase(host)
                && (port == -1 || port == 443)
                && path != null
                && (path.startsWith("/auth/v1/") || path.startsWith("/rest/v1/"));
    }
}
