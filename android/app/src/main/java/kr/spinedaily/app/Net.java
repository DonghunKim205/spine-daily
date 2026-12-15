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
            // 응답 쿠키도 웹뷰와 함께 쓰도록 저장
            java.util.List<String> sc = c.getHeaderFields().get("Set-Cookie");
            if (sc != null) for (String v : sc) CookieManager.getInstance().setCookie(cur, v);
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

    /** 상단 메뉴 글자로 판단: "로그아웃"이 보이면 로그인 상태, "로그인"만 보이면 로그아웃 상태, 모르면 null */
    static Boolean judgeHtml(String html) {
        String t = html.replaceAll("(?is)<script.*?</script>", " ").replaceAll("(?is)<style.*?</style>", " ");
        if (Pattern.compile(">\\s*(로그아웃|LOGOUT|Logout|Log out)\\s*<").matcher(t).find()) return Boolean.TRUE;
        if (Pattern.compile(">\\s*(로그인|LOGIN|Login|Log in)\\s*<").matcher(t).find()) return Boolean.FALSE;
        return null;
    }

    /** 앱의 쿠키(앱 안에서 로그인한 상태)로 도서관 첫 화면을 받아 판단 */
    static Boolean checkLibrary(String ua) {
        HttpURLConnection c = null;
        try {
            c = open(LIB, ua, null);
            if (c.getResponseCode() != 200) return null;
            byte[] b = readAll(c.getInputStream(), 3 * 1024 * 1024);
            String html = new String(b, Charset.forName(charsetOf(c)));
            return judgeHtml(html);
        } catch (Exception e) {
            return null;
        } finally {
            if (c != null) c.disconnect();
        }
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

    interface Done {
        void run(String message, boolean pdf);
    }

    /** 출판사 페이지에서 받은 파일: 웹뷰 쿠키로 받아서 저장. PDF면 앱 화면에 붙일 수 있게 따로 보관 */
    static void download(Context ctx, String url, String ua, String referer, String disposition, String mime, Done done) {
        new Thread(() -> {
            File tmp = new File(ctx.getCacheDir(), "dl.part");
            HttpURLConnection c = null;
            try {
                c = open(url, ua, referer);
                int code = c.getResponseCode();
                if (code != 200) throw new IOException("HTTP " + code);
                String cd = c.getHeaderField("Content-Disposition");
                if (cd == null) cd = disposition;
                String ct = c.getContentType();
                if (ct == null) ct = mime;
                try (InputStream in = c.getInputStream(); OutputStream out = new FileOutputStream(tmp)) {
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                }
                boolean pdf = isPdf(tmp);
                String name = safeName(URLUtil.guessFileName(c.getURL().toString(), cd, ct));
                if (pdf && !name.toLowerCase().endsWith(".pdf")) name = name.replaceAll("\\.[A-Za-z0-9]{1,5}$", "") + ".pdf";
                if (!pdf && ct != null && ct.contains("text/html")) {
                    done.run("PDF가 아니라 웹페이지가 받아졌어요. 도서관 로그인이나 출판사 권한을 확인해 주세요.", false);
                    return;
                }
                String where = saveToDownloads(ctx, tmp, name, pdf ? "application/pdf" : ct);
                if (pdf) {
                    File keep = new File(ctx.getCacheDir(), "incoming.pdf");
                    if (keep.exists()) keep.delete();
                    if (!tmp.renameTo(keep)) throw new IOException("cache");
                    prefs(ctx).edit().putString("pdf_pending", name).putLong("pdf_t", System.currentTimeMillis()).apply();
                    done.run("저장했어요: " + where + "\n앱 화면으로 돌아가면 논문에 붙어요", true);
                } else {
                    done.run("저장했어요: " + where, false);
                }
            } catch (Exception e) {
                done.run("받지 못했어요: " + e.getMessage(), false);
            } finally {
                if (c != null) c.disconnect();
                if (tmp.exists()) tmp.delete();
            }
        }).start();
    }
}
