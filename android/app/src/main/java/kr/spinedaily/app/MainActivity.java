package kr.spinedaily.app;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Base64;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.ServiceWorkerClient;
import android.webkit.ServiceWorkerController;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;

/** Spine Daily 10 사이트를 보여주는 메인 화면 */
public class MainActivity extends Activity {
    private static final int FILE_REQ = 7;
    private static final long EVERY = 10 * 60 * 1000L;   // 도서관 로그인 확인 간격

    private WebView web;
    private ValueCallback<Uri[]> fileCb;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable tick = new Runnable() {
        @Override public void run() {
            checkLibrary();
            handler.postDelayed(this, EVERY);
        }
    };

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0f172a"));
        setContentView(web);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setSupportMultipleWindows(false);
        s.setAllowFileAccess(false);
        s.setUserAgentString(Net.cleanUA(s.getUserAgentString()) + " SpineDailyApp/1");

        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);

        web.addJavascriptInterface(new Bridge(), "SDApp");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                return route(r.getUrl());
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return incomingPdf(r.getUrl());
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                pushLogin();
                deliverPdf();
            }
        });
        // 사이트의 서비스워커가 가로채는 요청도 같은 방식으로 처리
        ServiceWorkerController.getInstance().setServiceWorkerClient(new ServiceWorkerClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebResourceRequest r) {
                return incomingPdf(r.getUrl());
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                String type = "*/*";
                for (String a : p.getAcceptTypes()) {
                    if (a != null && a.contains("pdf")) { type = "application/pdf"; break; }
                }
                Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType(type);
                try {
                    startActivityForResult(Intent.createChooser(i, "파일 선택"), FILE_REQ);
                } catch (ActivityNotFoundException e) {
                    fileCb = null;
                    return false;
                }
                return true;
            }
        });
        // 사이트 안에서 만든 파일(즐겨찾기 내보내기, PDF 내보내기)은 다운로드/spine 10에 저장
        web.setDownloadListener((url, ua, cd, mime, len) -> {
            if (url.startsWith("blob:") || url.startsWith("data:")) {
                String js = "(async()=>{try{const a=[...document.querySelectorAll('a[download]')].find(x=>x.href===" + JSONObject.quote(url) + ");"
                        + "const n=(a&&a.download)||'spine-daily-file';const b=await (await fetch(" + JSONObject.quote(url) + ")).blob();"
                        + "const r=new FileReader();r.onload=()=>SDApp.saveFile(String(r.result).split(',')[1],n,b.type||'application/octet-stream');r.readAsDataURL(b)}"
                        + "catch(e){SDApp.toast('저장하지 못했어요')}})()";
                web.evaluateJavascript(js, null);
            } else {
                openBrowser(url);
            }
        });

        if (saved != null) web.restoreState(saved);
        else web.loadUrl(Net.SITE);
    }

    /** 우리 사이트는 이 화면에서, 다른 사이트(도서관·PubMed·출판사)는 앱 안 브라우저에서 */
    private boolean route(Uri u) {
        String scheme = u.getScheme() == null ? "" : u.getScheme();
        if (scheme.equals("http") || scheme.equals("https")) {
            Uri site = Uri.parse(Net.SITE);
            String path = u.getPath() == null ? "" : u.getPath();
            if (site.getHost().equals(u.getHost()) && path.startsWith(site.getPath())) return false;
            openBrowser(u.toString());
            return true;
        }
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, u));
        } catch (Exception e) {
            Toast.makeText(this, "열 수 없는 주소예요", Toast.LENGTH_SHORT).show();
        }
        return true;
    }

    private void openBrowser(String url) {
        Intent i = new Intent(this, BrowserActivity.class);
        i.putExtra("url", url);
        startActivity(i);
    }

    /** 앱 안 브라우저에서 받은 PDF를 사이트가 가져갈 수 있게 제공 (…/__app_pdf__/이름) */
    private WebResourceResponse incomingPdf(Uri u) {
        String path = u.getPath();
        if (path == null || !path.contains("/__app_pdf__/")) return null;
        File f = new File(getCacheDir(), "incoming.pdf");
        if (!f.exists()) return null;
        try {
            return new WebResourceResponse("application/pdf", null, new FileInputStream(f));
        } catch (IOException e) {
            return null;
        }
    }

    private WebView probe;

    /** 보이지 않는 웹뷰로 도서관 첫 화면을 열어, 실제로 그려진 상단 글자(로그인/로그아웃)를 읽음 */
    private void checkLibrary() {
        if (probe != null) return;
        final WebView pv = new WebView(this);
        probe = pv;
        WebSettings ps = pv.getSettings();
        ps.setJavaScriptEnabled(true);
        ps.setDomStorageEnabled(true);
        ps.setUserAgentString(Net.cleanUA(ps.getUserAgentString()));
        CookieManager.getInstance().setAcceptThirdPartyCookies(pv, true);
        pv.setWebViewClient(new WebViewClient() {
            boolean started = false;
            @Override
            public void onPageFinished(WebView v, String url) {
                if (started) return;
                started = true;
                handler.postDelayed(() -> judge(pv, 0), 1500);
            }
        });
        pv.loadUrl(Net.LIB);
        handler.postDelayed(() -> { if (probe == pv) endProbe(); }, 40000);
    }

    private void judge(WebView pv, int n) {
        if (probe != pv) return;
        pv.evaluateJavascript(BrowserActivity.JUDGE, val -> {
            if (probe != pv) return;
            if (val != null && val.contains("in")) {            // 로그아웃 글자가 보임 → 로그인 상태
                Net.saveLogin(this, Boolean.TRUE); pushLogin(); endProbe();
            } else if (n < 3) {                                   // 메뉴가 늦게 그려질 수 있어 몇 번 더 봄
                handler.postDelayed(() -> judge(pv, n + 1), 2000);
            } else {
                long seen = Net.prefs(this).getLong("lib_seen_in", 0);
                boolean recent = System.currentTimeMillis() - seen < 30 * 60 * 1000L;
                if (val != null && val.contains("out") && !recent) { Net.saveLogin(this, Boolean.FALSE); pushLogin(); }
                endProbe();
            }
        });
    }

    private void endProbe() {
        if (probe == null) return;
        WebView pv = probe;
        probe = null;
        pv.stopLoading();
        pv.destroy();
    }

    /** 최근 확인 결과를 사이트에 알려 버튼 색을 바꿈 */
    private void pushLogin() {
        SharedPreferences p = Net.prefs(this);
        long t = p.getLong("lib_t", 0);
        if (t == 0 || web == null) return;
        boolean on = p.getInt("lib_on", 0) == 1;
        web.evaluateJavascript("window.postMessage({sdLib:1,on:" + on + ",t:" + t + ",via:'app'},location.origin)", null);
    }

    private void deliverPdf() {
        SharedPreferences p = Net.prefs(this);
        String name = p.getString("pdf_pending", null);
        if (name == null || web == null) return;
        String js = "typeof window.sdAppPdf==='function'?(sdAppPdf(" + JSONObject.quote(name) + "),'ok'):'no'";
        web.evaluateJavascript(js, v -> {
            if (v != null && v.contains("ok")) p.edit().remove("pdf_pending").apply();
        });
    }

    @Override
    protected void onActivityResult(int req, int code, Intent data) {
        if (req == FILE_REQ && fileCb != null) {
            fileCb.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(code, data));
            fileCb = null;
            return;
        }
        super.onActivityResult(req, code, data);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
        pushLogin();
        deliverPdf();
        handler.removeCallbacks(tick);
        handler.postDelayed(tick, 3000);
    }

    @Override
    protected void onPause() {
        handler.removeCallbacks(tick);
        endProbe();
        web.onPause();
        CookieManager.getInstance().flush();
        super.onPause();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    /** 사이트에서 부르는 앱 기능 (우리 사이트에만 붙어 있음) */
    public class Bridge {
        @JavascriptInterface
        public boolean isApp() {
            return true;
        }

        @JavascriptInterface
        public void toast(String msg) {
            handler.post(() -> Toast.makeText(MainActivity.this, msg, Toast.LENGTH_LONG).show());
        }

        @JavascriptInterface
        public void checkLogin() {
            handler.post(MainActivity.this::checkLibrary);
        }

        @JavascriptInterface
        public void saveFile(String b64, String name, String mime) {
            new Thread(() -> {
                String msg;
                File tmp = new File(getCacheDir(), "save.part");
                try (FileOutputStream o = new FileOutputStream(tmp)) {
                    o.write(Base64.decode(b64, Base64.DEFAULT));
                    o.close();
                    msg = "저장했어요: " + Net.saveToDownloads(MainActivity.this, tmp, Net.safeName(name), mime);
                } catch (Exception e) {
                    msg = "저장하지 못했어요";
                } finally {
                    tmp.delete();
                }
                final String m = msg;
                handler.post(() -> Toast.makeText(MainActivity.this, m, Toast.LENGTH_LONG).show());
            }).start();
        }
    }
}
