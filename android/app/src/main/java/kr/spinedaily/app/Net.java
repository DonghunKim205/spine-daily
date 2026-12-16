package kr.spinedaily.app;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Environment;
import android.provider.MediaStore;
import android.webkit.CookieManager;
import android.webkit.URLUtil;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.Charset;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** 네트워크·저장 도우미: 도서관 로그인 확인, 파일 받기, 다운로드/spine 10 저장 */
final class Net {
    static final String SITE = "https://donghunkim205.github.io/spine-daily/";
    static final String LIB = "https://lib.cuk.ac.kr/";
    static final String FOLDER = "spine 10";
    static final String PREFS = "sd";

    private Net() {}

    /** 가톨릭대 도서관 쪽 주소인지 (성의교정·성심교정·로그인 서버 포함) */
    static boolean isLibHost(String host) {
        if (host == null) return false;
        host = host.toLowerCase();
        return host.endsWith("cuk.ac.kr") || host.endsWith("catholic.ac.kr");
    }

    /** 도서관 화면 상단 글자로 로그인 여부 판단: 'in' / 'out' / '' */
    static final String JUDGE = "(function(){ function scan(d,out){try{var els=d.querySelectorAll('a,button,span,li,input,img,div,p,strong,em'); for(var i=0;i<els.length;i++){var e=els[i],v=[]; if(e.tagName==='INPUT')v.push(e.value||'');if(e.tagName==='IMG')v.push(e.alt||''); v.push(e.getAttribute('title')||'',e.getAttribute('aria-label')||'');if(e.children.length<4)v.push(e.textContent||''); for(var k=0;k<v.length;k++){var y=String(v[k]).replace(/\\s+/g,'');if(y&&y.length<14)out.push(y)}} var f=d.querySelectorAll('iframe');for(var j=0;j<f.length;j++){try{scan(f[j].contentDocument,out)}catch(x){}}}catch(x){}return out} var t=scan(document,[]);function hit(re){for(var i=0;i<t.length;i++)if(re.test(t[i]))return true;return false} if(hit(/^(로그아웃|logout|log-?out|signout|sign-?out)$/i))return 'in'; if(hit(/^(로그인|login|log-?in|signin|sign-?in)$/i))return 'out';return '';})()";

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    /** 웹뷰 사용자 에이전트에서 "; wv"를 빼서 일반 크롬처럼 보이게 (일부 출판사가 웹뷰를 막음) */
    static String cleanUA(String ua) {
        if (ua == null) return "";
        return ua.replace("; wv", "").replaceAll("Version/[0-9.]+ ", "");
    }

    /** 응답을 따라가며 연다 (다른 호스트로 넘어가는 리다이렉트 포함, 최대 8번) */
    static HttpURLConnection open(String url, String ua, String referer) throws IOException {
        String cur = url;
        for (int i = 0; i < 8; i++) {
            HttpURLConnection c = (HttpURLConnection) new URL(cur).openConnection();
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(20000);
            c.setReadTimeout(60000);
            if (ua != null && !ua.isEmpty()) c.setRequestProperty("User-Agent", ua);
            if (referer != null && !referer.isEmpty()) c.setRequestProperty("Referer", referer);
            c.setRequestProperty("Accept", "application/pdf,text/html,application/xhtml+xml,*/*;q=0.8");
            String ck = CookieManager.getInstance().getCookie(cur);
            if (ck != null && !ck.isEmpty()) c.setRequestProperty("Cookie", ck);
            int code = c.getResponseCode();
            if (code >= 300 && code < 400) {
                String loc = c.getHeaderField("Location");
                c.disconnect();
                if (loc == null) throw new IOException("redirect without location");
                cur = new URL(new URL(cur), loc).toString();
                continue;
            }
            return c;
        }
        throw new IOException("too many redirects");
    }

    static String charsetOf(HttpURLConnection c) {
        String ct = c.getContentType();
        if (ct != null) {
            Matcher m = Pattern.compile("charset=([\\w-]+)", Pattern.CASE_INSENSITIVE).matcher(ct);
            if (m.find()) return m.group(1);
        }
        return "UTF-8";
    }

    static byte[] readAll(InputStream in, int max) throws IOException {
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) {
            bo.write(buf, 0, n);
            if (bo.size() > max) break;
        }
        return bo.toByteArray();
    }

    static void saveLogin(Context ctx, Boolean on) {
        if (on == null) return;
        prefs(ctx).edit().putInt("lib_on", on ? 1 : 0).putLong("lib_t", System.currentTimeMillis()).apply();
    }

    static boolean isPdf(File f) {
        try (FileInputStream in = new FileInputStream(f)) {
            byte[] h = new byte[1024];
            int n = in.read(h);
            String s = new String(h, 0, Math.max(0, n), Charset.forName("ISO-8859-1"));
            return s.contains("%PDF");
        } catch (IOException e) {
            return false;
        }
    }

    static String safeName(String name) {
        String n = name == null ? "file" : name.replaceAll("[\\\\/:*?\"<>|]+", " ").trim();
        if (n.isEmpty()) n = "file";
        if (n.length() > 120) n = n.substring(0, 120);
        return n;
    }

    /** 다운로드/spine 10 폴더에 저장 (안드로이드 10 이상, 권한 필요 없음) */
    static String saveToDownloads(Context ctx, File src, String name, String mime) throws IOException {
        ContentResolver cr = ctx.getContentResolver();
        ContentValues v = new ContentValues();
        v.put(MediaStore.Downloads.DISPLAY_NAME, name);
        v.put(MediaStore.Downloads.MIME_TYPE, mime == null || mime.isEmpty() ? "application/octet-stream" : mime);
        v.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/" + FOLDER);
        v.put(MediaStore.Downloads.IS_PENDING, 1);
        Uri uri = cr.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
        if (uri == null) throw new IOException("cannot create file");
        try (InputStream in = new FileInputStream(src); OutputStream out = cr.openOutputStream(uri)) {
            if (out == null) throw new IOException("cannot open file");
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        }
        ContentValues done = new ContentValues();
        done.put(MediaStore.Downloads.IS_PENDING, 0);
        cr.update(uri, done, null, null);
        return Environment.DIRECTORY_DOWNLOADS + "/" + FOLDER + "/" + name;
    }

    /** 받기 결과: PDF 저장됨 / 다른 파일 저장됨 / 웹페이지만 받아짐(브라우저로 다시 시도) / 실패 */
    static final int SAVED_PDF = 1, SAVED_OTHER = 0, GOT_HTML = 2, FAILED = 3;

    interface Done {
        void run(String message, int kind);
    }

    /** 웹뷰 안에서 받은 파일(tmp)을 PDF면 다운로드/spine 10에 저장하고 앱 화면에 붙일 준비 */
    static void storeFetched(Context ctx, File tmp, String finalUrl, String cd, String ct, Done done) {
        try {
            if (!isPdf(tmp)) {
                done.run("PDF가 아닌 파일이 왔어요", FAILED);
                return;
            }
            String name = safeName(URLUtil.guessFileName(finalUrl, cd, "application/pdf"));
            if (!name.toLowerCase().endsWith(".pdf")) name = name.replaceAll("\\.[A-Za-z0-9]{1,5}$", "") + ".pdf";
            String where = saveToDownloads(ctx, tmp, name, "application/pdf");
            File keep = new File(ctx.getCacheDir(), "incoming.pdf");
            if (keep.exists()) keep.delete();
            if (!tmp.renameTo(keep)) throw new IOException("cache");
            prefs(ctx).edit().putString("pdf_pending", name).putLong("pdf_t", System.currentTimeMillis()).apply();
            done.run("저장했어요: " + where + "\n앱 화면으로 돌아가면 논문에 붙어요", SAVED_PDF);
        } catch (Exception e) {
            done.run("받지 못했어요: " + e.getMessage(), FAILED);
        } finally {
            if (tmp.exists()) tmp.delete();
        }
    }

    /** 출판사 '중간 페이지'(예: ScienceDirect pdfft)에 숨어 있는 진짜 PDF 주소 찾기 */
    static String findPdfUrl(String html, String base) {
        String[] pats = {
                "http-equiv=[\"']?refresh[\"']?[^>]*url=([^\"'>\\s]+)",
                "(https?:[^\"'\\s<>]*pdf\\.sciencedirectassets\\.com[^\"'\\s<>]*)",
                "(?:window\\.)?location(?:\\.href)?\\s*=\\s*[\"']([^\"']+)[\"']",
                "<(?:iframe|embed)[^>]+src=[\"']([^\"']+)[\"']",
                "<meta[^>]+name=[\"']citation_pdf_url[\"'][^>]+content=[\"']([^\"']+)[\"']",
                "(https?:[^\"'\\s<>]+\\.pdf(?:\\?[^\"'\\s<>]*)?)"
        };
        for (String p : pats) {
            Matcher m = Pattern.compile(p, Pattern.CASE_INSENSITIVE).matcher(html);
            while (m.find()) {
                String u = m.group(1).replace("&amp;", "&").replace("\\/", "/");
                String low = u.toLowerCase();
                // PDF 주소처럼 보이는 것만 (추적용 1px 그림·스크립트 등은 건너뜀)
                if (!low.contains("pdf")) continue;
                if (low.matches(".*\\.(png|gif|jpe?g|svg|webp|js|css|ico)(\\?.*)?$")) continue;
                try {
                    return new URL(new URL(base), u).toString();
                } catch (Exception ignored) { }
            }
        }
        return null;
    }

    /** 출판사 페이지에서 받은 파일: 웹뷰 쿠키로 받아서 저장. PDF면 앱 화면에 붙일 수 있게 따로 보관 */
    static void download(Context ctx, String url, String ua, String referer, String disposition, String mime, Done done) {
        new Thread(() -> {
            File tmp = new File(ctx.getCacheDir(), "dl.part");
            HttpURLConnection c = null;
            try {
                String cur = url, ref = referer;
                for (int hop = 0; hop < 3; hop++) {
                    if (c != null) c.disconnect();
                    c = open(cur, ua, ref);
                    int code = c.getResponseCode();
                    if (code != 200) throw new IOException("HTTP " + code);
                    String cd = c.getHeaderField("Content-Disposition");
                    if (cd == null && hop == 0) cd = disposition;
                    String ct = c.getContentType();
                    if (ct == null) ct = mime;
                    try (InputStream in = c.getInputStream(); OutputStream out = new FileOutputStream(tmp)) {
                        byte[] buf = new byte[65536];
                        int n;
                        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                    }
                    boolean pdf = isPdf(tmp);
                    if (!pdf && ct != null && ct.contains("text/html")) {
                        // 중간 페이지면 그 안의 PDF 주소로 한 번 더
                        String html;
                        try (InputStream in = new java.io.FileInputStream(tmp)) {
                            html = new String(readAll(in, 2 * 1024 * 1024), Charset.forName(charsetOf(c)));
                        }
                        String next = findPdfUrl(html, c.getURL().toString());
                        if (next != null && !next.equals(cur)) { ref = c.getURL().toString(); cur = next; continue; }
                        done.run("브라우저 화면에서 다시 여는 중…", GOT_HTML);
                        return;
                    }
                    if (!pdf && (hop > 0 || "application/pdf".equals(mime) || url.toLowerCase().contains("pdf"))) {
                        done.run("브라우저 화면에서 다시 여는 중…", GOT_HTML);
                        return;
                    }
                    String name = safeName(URLUtil.guessFileName(c.getURL().toString(), cd, ct));
                    if (pdf && !name.toLowerCase().endsWith(".pdf")) name = name.replaceAll("\\.[A-Za-z0-9]{1,5}$", "") + ".pdf";
                    String where = saveToDownloads(ctx, tmp, name, pdf ? "application/pdf" : ct);
                    if (pdf) {
                        File keep = new File(ctx.getCacheDir(), "incoming.pdf");
                        if (keep.exists()) keep.delete();
                        if (!tmp.renameTo(keep)) throw new IOException("cache");
                        prefs(ctx).edit().putString("pdf_pending", name).putLong("pdf_t", System.currentTimeMillis()).apply();
                        done.run("저장했어요: " + where + "\n앱 화면으로 돌아가면 논문에 붙어요", SAVED_PDF);
                    } else {
                        done.run("저장했어요: " + where, SAVED_OTHER);
                    }
                    return;
                }
                done.run("브라우저 화면에서 다시 여는 중…", GOT_HTML);
            } catch (Exception e) {
                done.run("받지 못했어요: " + e.getMessage(), FAILED);
            } finally {
                if (c != null) c.disconnect();
                if (tmp.exists()) tmp.delete();
            }
        }).start();
    }
}
