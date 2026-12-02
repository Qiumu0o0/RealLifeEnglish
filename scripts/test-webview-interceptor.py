"""Exercise the production interceptor body with JVM request/asset test doubles."""
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
source = (root / 'android/app/src/main/java/com/qiumu/reallifeenglish/MainActivity.java').read_text(encoding='utf-8')
start = source.index('public WebResourceResponse shouldInterceptRequest(')
opening = source.index('{', start)
depth = 1
end = opening + 1
while depth:
    depth += (source[end] == '{') - (source[end] == '}')
    end += 1
method = source[start:end]
harness = r'''
package com.qiumu.reallifeenglish;
import java.io.*;
import java.net.URI;
import java.nio.file.*;
import java.util.Base64;
public class InterceptorTest {
    static final String HOST="appassets.androidplatform.net";
    static class WebView {}
    static class Uri {
        final URI value; Uri(String url){value=URI.create(url);}
        public String toString(){return value.toString();}
        String getScheme(){return value.getScheme();}
        String getHost(){return value.getHost();}
        String getPath(){return value.getPath();}
        int getPort(){return value.getPort();}
    }
    static class WebResourceRequest {
        final Uri uri; final boolean main;
        WebResourceRequest(String url, boolean main){this.uri=new Uri(url);this.main=main;}
        Uri getUrl(){return uri;} boolean isForMainFrame(){return main;}
    }
    static class WebResourceResponse {
        final InputStream data; final String mime,encoding; final int status;
        WebResourceResponse(String mime,String encoding,InputStream data){this(mime,encoding,200,"OK",null,data);}
        WebResourceResponse(String mime,String encoding,int status,String reason,Object headers,InputStream data){this.mime=mime;this.encoding=encoding;this.status=status;this.data=data;}
    }
    static class Assets { InputStream open(String path)throws IOException{return Files.newInputStream(Paths.get(path));} }
    Assets getAssets(){return new Assets();}
    // Insert the actual method, not a rewritten approximation of its decisions.
    METHOD_BODY
    static void check(boolean value,String message){if(!value)throw new AssertionError(message);}
    public static void main(String[] args)throws Exception {
        InterceptorTest client=new InterceptorTest();
        String file="images/vocabulary/b3dc5afe79f7c887e454.jpg";
        byte[] ribs=Files.readAllBytes(Paths.get(file));
        String embedded="data:image/jpeg;base64,"+Base64.getEncoder().encodeToString(ribs);
        check(client.shouldInterceptRequest(null,new WebResourceRequest(embedded,false))==null,"Ribs data image was blocked");
        check(client.shouldInterceptRequest(null,new WebResourceRequest("data:image/png;base64,iVBORw0KGgo=",false))==null,"PNG data image was blocked");
        WebResourceResponse local=client.shouldInterceptRequest(null,new WebResourceRequest("https://"+HOST+"/assets/"+file,false));
        check("image/jpeg".equals(local.mime)&&local.encoding==null,"Incorrect binary response");
        check(java.util.Arrays.equals(ribs,local.data.readAllBytes()),"Ribs asset bytes changed");
        check(client.shouldInterceptRequest(null,new WebResourceRequest(embedded,true))!=null,"Top-level data navigation allowed");
        check(client.shouldInterceptRequest(null,new WebResourceRequest("data:text/html;base64,PHNjcmlwdD4=",false))!=null,"HTML data allowed");
        check(client.shouldInterceptRequest(null,new WebResourceRequest("https://example.com/a.jpg",false))!=null,"Unexpected remote image allowed");
        System.out.println("Production interceptor: Ribs asset bytes, embedded JPEG/PNG and blocked document requests OK");
    }
}
'''.replace('METHOD_BODY', method)
output = root / 'tmp/interceptor-test'
output.mkdir(parents=True, exist_ok=True)
java = output / 'InterceptorTest.java'
java.write_text(harness, encoding='utf-8')
policy = root / 'android/app/src/main/java/com/qiumu/reallifeenglish/NetworkPolicy.java'
subprocess.run(['javac', '-encoding', 'UTF-8', '-d', str(output), str(policy), str(java)], check=True, cwd=root)
subprocess.run(['java', '-cp', str(output), 'com.qiumu.reallifeenglish.InterceptorTest'], check=True, cwd=root)
