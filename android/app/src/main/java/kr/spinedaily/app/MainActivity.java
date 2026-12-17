package kr.spinedaily.app;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.util.Base64;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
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
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;

/**
 * Spine Daily 10 앱 화면.
 * 사이트(web) 위에 앱 안 브라우저(panel)를 겹쳐 두고, ✕ 닫기는 브라우저를 '숨기기'만 함.
 * 그래서 도서관 로그인 상태(쿠키·세션)와 보던 페이지가 그대로 유지됨.
 */
public class MainActivity extends Activity {
    private static final int FILE_REQ = 7;
    private static final int SAVE_REQ = 8;
    private File saveSrc;   // 💾 저장할 PDF (위치 고르는 동안 보관)
    private static final long EVERY = 10 * 60 * 1000L;   // 도서관 로그인 확인 간격

    private WebView web;          // Spine Daily 10 사이트
    private LinearLayout panel;   // 앱 안 브라우저 (도서관·PubMed·출판사)
    private WebView bweb;
    private TextView btitle;
    private ProgressBar bbar;
    private ValueCallback<Uri[]> fileCb;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable tick = new Runnable() {
        @Override public void run() {
            checkLibrary();
            handler.postDelayed(this, EVERY);
        }
    };

    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#0f172a"));
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0f172a"));
        root.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        buildPanel();
        root.addView(panel, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);

        CookieManager.getInstance().setAcceptCookie(true);
        setupSite();

        if (saved != null) {
            web.restoreState(saved);
            Bundle b = saved.getBundle("browser");
            if (b != null) bweb.restoreState(b);
            if (saved.getBoolean("browserOpen", false)) panel.setVisibility(View.VISIBLE);
        } else {
            String open = getIntent().getStringExtra("open");
            web.loadUrl(Net.SITE + (open == null ? "" : open));
        }
        Alarm.schedule(this);   // 알림이 켜져 있으면 예약 유지
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        String open = intent.getStringExtra("open");
        if (open != null) {                     // 알림을 눌러 들어온 경우: Today 화면
            panel.setVisibility(View.GONE);
            web.loadUrl(Net.SITE + open);
        }
    }

    // ------------------------------------------------------------------ 사이트 화면
    private void setupSite() {
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setSupportMultipleWindows(false);
        s.setAllowFileAccess(false);
        s.setUserAgentString(Net.cleanUA(s.getUserAgentString()) + " SpineDailyApp/1");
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
                pushUpdate();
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

    // ------------------------------------------------------------------ 앱 안 브라우저 (닫아도 유지)
    private TextView barButton(String text) {
        TextView b = new TextView(this);
        b.setText(text);
        b.setTextColor(Color.WHITE);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        b.setGravity(Gravity.CENTER);
        b.setPadding(dp(14), 0, dp(14), 0);
        b.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.MATCH_PARENT));
        TypedValue tv = new TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackground, tv, true);
        b.setBackgroundResource(tv.resourceId);
        return b;
    }

    private void buildPanel() {
        panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setBackgroundColor(Color.parseColor("#0f172a"));
        panel.setVisibility(View.GONE);
        panel.setClickable(true);

        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(50)));
        TextView close = barButton("✕ 닫기");
        close.setTypeface(Typeface.DEFAULT_BOLD);
        close.setOnClickListener(v -> hideBrowser());
        btitle = new TextView(this);
        btitle.setTextColor(Color.parseColor("#cbd5e1"));
        btitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        btitle.setSingleLine(true);
        btitle.setEllipsize(TextUtils.TruncateAt.END);
        btitle.setGravity(Gravity.CENTER_VERTICAL);
        btitle.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
        TextView ext = barButton("↗");
        ext.setContentDescription("다른 브라우저로 열기");
        ext.setOnClickListener(v -> {
            String u = bweb.getUrl();
            if (u == null) return;
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(u)));
            } catch (Exception e) {
                Toast.makeText(this, "열 수 없어요", Toast.LENGTH_SHORT).show();
            }
        });
        top.addView(close);
        top.addView(btitle);
        top.addView(ext);

        bbar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bbar.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(3)));
        bbar.setMax(100);

        bweb = new WebView(this);
        bweb.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        panel.addView(top);
        panel.addView(bbar);
        panel.addView(bweb);

        WebSettings s = bweb.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setSupportMultipleWindows(false);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setAllowFileAccess(false);
        s.setUserAgentString(Net.cleanUA(s.getUserAgentString()));
        CookieManager.getInstance().setAcceptThirdPartyCookies(bweb, true);

        bweb.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                String sc = u.getScheme() == null ? "" : u.getScheme();
                if (sc.equals("http") || sc.equals("https")) return false;
                try {
                    if (sc.equals("intent")) {
                        Intent i = Intent.parseUri(u.toString(), Intent.URI_INTENT_SCHEME);
                        String fb = i.getStringExtra("browser_fallback_url");
                        if (fb != null) { v.loadUrl(fb); return true; }
                        startActivity(i);
                    } else {
                        startActivity(new Intent(Intent.ACTION_VIEW, u));
                    }
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "열 수 없는 주소예요", Toast.LENGTH_SHORT).show();
                }
                return true;
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                CookieManager.getInstance().flush();
                if (isLibPage()) {
                    // 상단 메뉴가 늦게 그려질 수 있어 0.3초·1.5초·4초 뒤 다시 확인 (마지막 결과가 남음)
                    for (int d : new int[]{300, 1500, 4000}) v.postDelayed(() -> judgeBrowser(false), d);
                }
            }
        });
        bweb.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onReceivedTitle(WebView v, String t) {
                btitle.setText(t);
            }

            @Override
            public void onProgressChanged(WebView v, int p) {
                bbar.setProgress(p);
                bbar.setVisibility(p >= 100 ? View.INVISIBLE : View.VISIBLE);
            }
        });
        // PDF 받기: 앱 안 로그인 그대로 받아서 다운로드/spine 10에 저장
        bweb.setDownloadListener((url, ua, cd, mime, len) -> {
            if (url.startsWith("blob:") || url.startsWith("data:")) {
                Toast.makeText(this, "이 사이트는 앱 안에서 바로 받을 수 없어요. ↗ 버튼으로 다른 브라우저에서 받아 주세요.", Toast.LENGTH_LONG).show();
                return;
            }
            Toast.makeText(this, "받는 중…", Toast.LENGTH_SHORT).show();
            Net.download(getApplicationContext(), url, bweb.getSettings().getUserAgentString(), bweb.getUrl(), cd, mime,
                    (msg, kind) -> handler.post(() -> afterDownload(url, msg, kind)));
        });
    }

    private String triedFetch, triedLoad;   // 같은 주소로 다시 시도한 단계 기억

    /**
     * 받기 순서: ① 앱이 직접 받기 → ② (출판사가 403 등으로 막으면) 보이지 않는 브라우저 창이
     * 그 출판사 주소 안에서 직접 받기 → ③ 브라우저 화면이 주소를 열어 따라가기 → ④ 크롬 안내
     */
    private void afterDownload(String url, String msg, int kind) {
        if (kind == Net.SAVED_PDF || kind == Net.SAVED_OTHER) {
            triedFetch = triedLoad = null;
            Toast.makeText(getApplicationContext(), msg, Toast.LENGTH_LONG).show();
            if (kind == Net.SAVED_PDF) { hideBrowser(); deliverPdf(); }   // 받은 뒤 앱 화면으로 돌아가 논문에 붙임
            return;
        }
        if (!url.equals(triedFetch)) {
            triedFetch = url;
            Toast.makeText(this, "다른 방식으로 다시 받는 중…", Toast.LENGTH_SHORT).show();
            fetchInBrowser(url);
            return;
        }
        if (!url.equals(triedLoad) && !url.equals(bweb.getUrl())) {
            triedLoad = url;
            Toast.makeText(this, "브라우저 화면에서 다시 여는 중…", Toast.LENGTH_SHORT).show();
            bweb.loadUrl(url);
            return;
        }
        triedFetch = triedLoad = null;
        Toast.makeText(this, "이 출판사는 앱 안에서 PDF를 받을 수 없어요 (" + msg + "). ↗ 버튼으로 크롬에서 받은 뒤 📎로 붙여 주세요.", Toast.LENGTH_LONG).show();
    }

    // ---- ② 보이지 않는 브라우저 창으로 받기: 출판사 주소의 빈 페이지를 연 뒤 그 안에서 fetch (일반 브라우저와 같은 방식)
    private WebView fetcher;
    private FileOutputStream fout;
    private File fFile;
    private String fUrl;

    private void fetchInBrowser(String url) {
        endFetcher();
        Uri u = Uri.parse(url);
        if (u.getScheme() == null || u.getHost() == null) { afterDownload(url, "주소 오류", Net.FAILED); return; }
        String origin = u.getScheme() + "://" + u.getHost() + (u.getPort() > 0 ? ":" + u.getPort() : "");
        try {
            fFile = new File(getCacheDir(), "fetch.part");
            fout = new FileOutputStream(fFile);
        } catch (IOException e) {
            afterDownload(url, "저장 공간 오류", Net.FAILED);
            return;
        }
        fUrl = url;
        final WebView fw = new WebView(this);
        fetcher = fw;
        WebSettings s = fw.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setUserAgentString(bweb.getSettings().getUserAgentString());
        CookieManager.getInstance().setAcceptThirdPartyCookies(fw, true);
        fw.addJavascriptInterface(new FetchBridge(fw), "SDFetch");
        final String js = "(async()=>{try{const r=await fetch(" + JSONObject.quote(url) + ",{credentials:'include'});"
                + "if(!r.ok){SDFetch.fail('HTTP '+r.status);return}"
                + "const b=new Uint8Array(await r.arrayBuffer());const N=786432;"
                + "for(let i=0;i<b.length;i+=N){let s='';const c=b.subarray(i,i+N);"
                + "for(let j=0;j<c.length;j+=8192)s+=String.fromCharCode.apply(null,c.subarray(j,j+8192));SDFetch.chunk(btoa(s))}"
                + "SDFetch.end(r.headers.get('content-type')||'',r.headers.get('content-disposition')||'',r.url||'')}"
                + "catch(e){SDFetch.fail(String(e))}})()";
        fw.setWebViewClient(new WebViewClient() {
            boolean started = false;
            @Override
            public void onPageFinished(WebView v, String u2) {
                if (started || fetcher != fw) return;
                started = true;
                v.evaluateJavascript(js, null);
            }
        });
        fw.loadUrl(origin + "/robots.txt");
        handler.postDelayed(() -> { if (fetcher == fw) fetchFailed(fw, "시간 초과"); }, 120000);
    }

    private void fetchFailed(WebView fw, String why) {
        if (fetcher != fw) return;
        String url = fUrl;
        endFetcher();
        afterDownload(url, why, Net.FAILED);
    }

    private void endFetcher() {
        if (fout != null) { try { fout.close(); } catch (IOException ignored) { } fout = null; }
        if (fetcher != null) {
            WebView fw = fetcher;
            fetcher = null;
            handler.post(() -> { fw.stopLoading(); fw.destroy(); });
        }
    }

    /** 보이지 않는 받기 창 전용 다리 (이 창은 우리 스크립트만 실행) */
    public class FetchBridge {
        private final WebView fw;
        FetchBridge(WebView fw) { this.fw = fw; }

        @JavascriptInterface
        public void chunk(String b64) {
            try {
                if (fout != null && fetcher == fw) fout.write(Base64.decode(b64, Base64.DEFAULT));
            } catch (IOException e) {
                handler.post(() -> fetchFailed(fw, "저장 오류"));
            }
        }

        @JavascriptInterface
        public void end(String ct, String cd, String finalUrl) {
            handler.post(() -> {
                if (fetcher != fw) return;
                final String url = fUrl;
                final File f = fFile;
                try { fout.close(); } catch (IOException ignored) { }
                fout = null;
                File tmp = new File(getCacheDir(), "dl.part");
                if (tmp.exists()) tmp.delete();
                f.renameTo(tmp);
                endFetcher();
                new Thread(() -> Net.storeFetched(getApplicationContext(), tmp, finalUrl.isEmpty() ? url : finalUrl, cd, ct,
                        (msg, kind) -> handler.post(() -> afterDownload(url, msg, kind)))).start();
            });
        }

        @JavascriptInterface
        public void fail(String why) {
            handler.post(() -> fetchFailed(fw, why));
        }
    }

    private void openBrowser(String url) {
        panel.setVisibility(View.VISIBLE);
        String cur = bweb.getUrl();
        if (cur == null || !cur.equals(url)) bweb.loadUrl(url);
    }

    /** ✕ 닫기: 브라우저를 없애지 않고 숨김 (도서관 로그인·보던 페이지 유지) */
    private void hideBrowser() {
        if (isLibPage()) judgeBrowser(false);
        CookieManager.getInstance().flush();
        panel.setVisibility(View.GONE);
        pushLogin();
    }

    private boolean isLibPage() {
        String url = bweb.getUrl();
        if (url == null) return false;
        return Net.isLibHost(Uri.parse(url).getHost());
    }

    /** 브라우저에 떠 있는 도서관 화면의 상단 글자로 판단 */
    private void judgeBrowser(boolean quiet) {
        if (!isLibPage()) return;
        bweb.evaluateJavascript(Net.JUDGE, val -> {
            if (val == null) return;
            SharedPreferences p = Net.prefs(this);
            if (val.contains("in")) {
                if (!quiet && p.getInt("lib_on", 0) != 1)
                    Toast.makeText(this, "✓ 도서관 로그인 확인됨", Toast.LENGTH_SHORT).show();
                Net.saveLogin(this, Boolean.TRUE);
            } else if (val.contains("out")) {
                Net.saveLogin(this, Boolean.FALSE);
            }
            pushLogin();
        });
    }

    /** 10분마다: 브라우저가 숨겨진 채 도서관 화면에 있으면 새로 고쳐서 다시 확인 */
    private void checkLibrary() {
        if (panel.getVisibility() != View.VISIBLE && isLibPage()) bweb.reload();
    }

    // ------------------------------------------------------------------ 사이트와 주고받기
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

    /** 최근 확인 결과를 사이트에 알려 버튼 색을 바꿈 */
    private void pushLogin() {
        SharedPreferences p = Net.prefs(this);
        long t = p.getLong("lib_t", 0);
        if (t == 0 || web == null) return;
        boolean on = p.getInt("lib_on", 0) == 1;
        web.evaluateJavascript("window.postMessage({sdLib:1,on:" + on + ",t:" + t + ",via:'app'},location.origin)", null);
    }

    /** 새 버전이 있으면 첫 화면에 업데이트 버튼을 띄움 */
    void pushUpdate() {
        if (web == null) return;
        SharedPreferences p = Net.prefs(this);
        long latest = p.getLong("upd_latest", 0), mine = Updater.myVersion(this);
        web.evaluateJavascript("window.sdUpd&&sdUpd(" + latest + "," + mine + "," + JSONObject.quote(p.getString("upd_name", "")) + ")", null);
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

    // ------------------------------------------------------------------ 화면 생명주기
    @Override
    protected void onActivityResult(int req, int code, Intent data) {
        if (req == SAVE_REQ) {
            final File src = saveSrc;
            saveSrc = null;
            if (code == RESULT_OK && data != null && data.getData() != null && src != null) {
                final Uri dest = data.getData();
                new Thread(() -> {
                    String msg = "저장했어요";
                    try (java.io.InputStream in = new FileInputStream(src);
                         java.io.OutputStream out = getContentResolver().openOutputStream(dest)) {
                        if (out == null) throw new IOException("open");
                        byte[] buf = new byte[65536];
                        int n;
                        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                    } catch (IOException e) {
                        msg = "저장하지 못했어요";
                    }
                    final String m = msg;
                    handler.post(() -> Toast.makeText(this, m, Toast.LENGTH_SHORT).show());
                }).start();
            }
            return;
        }
        if (req == FILE_REQ && fileCb != null) {
            fileCb.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(code, data));
            fileCb = null;
            return;
        }
        super.onActivityResult(req, code, data);
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
        bweb.onResume();
        pushLogin();
        deliverPdf();
        Updater.check(this, false);   // 새 버전 안내 (6시간에 한 번)
        handler.removeCallbacks(tick);
        handler.postDelayed(tick, EVERY);
    }

    @Override
    protected void onPause() {
        handler.removeCallbacks(tick);
        web.onPause();
        bweb.onPause();
        CookieManager.getInstance().flush();
        super.onPause();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
        Bundle b = new Bundle();
        bweb.saveState(b);
        out.putBundle("browser", b);
        out.putBoolean("browserOpen", panel.getVisibility() == View.VISIBLE);
    }

    @Override
    public void onBackPressed() {
        if (panel.getVisibility() == View.VISIBLE) {
            if (bweb.canGoBack()) bweb.goBack();
            else hideBrowser();
            return;
        }
        // 사이트에 열린 창(논문 창, PDF, 사용법 등)이 있으면 그것부터 닫음
        web.evaluateJavascript("typeof window.sdBack==='function'&&window.sdBack()", v -> {
            if ("true".equals(v)) return;
            if (web.canGoBack()) web.goBack();
            else moveTaskToBack(true);   // 앱을 끄지 않고 뒤로 보냄 → 다시 열면 로그인 유지
        });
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

        /** 앱 버전 (사이트 사용법 화면에 표시) */
        @JavascriptInterface
        public String appVersion() {
            try {
                return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            } catch (Exception e) {
                return "";
            }
        }

        /** 화면 방향: 'land' 가로 고정, 'port' 세로 고정, 그 밖은 휴대폰 설정(자동 회전)을 따름.
         *  휴대폰 자체가 돌아가므로 키보드와 스크롤도 그 방향에 맞게 동작함 */
        @JavascriptInterface
        public void setOrientation(String m) {
            handler.post(() -> setRequestedOrientation(
                    "land".equals(m) ? android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                    : "port".equals(m) ? android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT
                    : android.content.pm.ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED));
        }

        /** 첫 화면 업데이트 버튼: 바로 새 APK를 받아 설치 화면 열기 */
        @JavascriptInterface
        public void startUpdate() {
            handler.post(() -> Updater.download(MainActivity.this));
        }

        /** 사용자가 직접 '업데이트 확인'을 눌렀을 때 */
        @JavascriptInterface
        public void checkUpdate() {
            handler.post(() -> Updater.check(MainActivity.this, true));
        }

        /** 🔔 알림 설정 읽기: {"on":true,"h":7,"m":30,"wk":false} */
        @JavascriptInterface
        public String getAlarm() {
            Context c = MainActivity.this;
            return "{\"on\":" + Alarm.on(c) + ",\"h\":" + Alarm.hour(c) + ",\"m\":" + Alarm.minute(c) + ",\"wk\":" + Alarm.weekdays(c) + "}";
        }

        /** 🔔 알림 설정 저장 (켤 때 안드로이드 13 이상이면 알림 허용을 물음) */
        @JavascriptInterface
        public void setAlarm(boolean on, int h, int m, boolean wk) {
            handler.post(() -> {
                Alarm.save(MainActivity.this, on, Math.max(0, Math.min(23, h)), Math.max(0, Math.min(59, m)), wk);
                if (on && android.os.Build.VERSION.SDK_INT >= 33
                        && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 9);
                }
                String t = String.format(java.util.Locale.KOREA, "%02d:%02d", h, m);
                Toast.makeText(MainActivity.this, on ? (wk ? "평일 " : "매일 ") + t + "에 알려 드려요" : "알림을 껐어요", Toast.LENGTH_SHORT).show();
            });
        }

        /** 알림이 어떻게 보이는지 바로 한 번 띄워 보기 */
        @JavascriptInterface
        public void testAlarm() {
            handler.post(() -> {
                if (android.os.Build.VERSION.SDK_INT >= 33
                        && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 9);
                    return;
                }
                Alarm.show(MainActivity.this);
            });
        }

        @JavascriptInterface
        public void checkLogin() {
            handler.post(() -> judgeBrowser(true));
        }

        // ---- PDF 보내기 (사이트가 조각으로 나눠 넘김 → 안드로이드 공유창)
        private FileOutputStream shareOut;
        private File shareFile;

        @JavascriptInterface
        public void shareBegin(String name) {
            try {
                File d = SharedFiles.dir(MainActivity.this);
                File[] old = d.listFiles();
                if (old != null) for (File f : old) f.delete();      // 지난번 보낸 파일 정리
                String n = Net.safeName(name);
                if (!n.matches(".*\\.[A-Za-z0-9]{2,5}$")) n = n + ".pdf";   // 확장자가 없을 때만 .pdf
                shareFile = new File(d, n);
                shareOut = new FileOutputStream(shareFile);
            } catch (IOException e) {
                shareOut = null;
            }
        }

        @JavascriptInterface
        public void shareChunk(String b64) {
            try {
                if (shareOut != null) shareOut.write(Base64.decode(b64, Base64.DEFAULT));
            } catch (IOException e) {
                shareOut = null;
            }
        }

        @JavascriptInterface
        public void shareEnd(String title) {
            final File f = shareFile;
            boolean ok = shareOut != null;
            try { if (shareOut != null) shareOut.close(); } catch (IOException e) { ok = false; }
            shareOut = null;
            if (!ok || f == null) {
                handler.post(() -> Toast.makeText(MainActivity.this, "보낼 파일을 준비하지 못했어요", Toast.LENGTH_SHORT).show());
                return;
            }
            handler.post(() -> {
                Uri uri = SharedFiles.uriFor(f);
                Intent send = new Intent(Intent.ACTION_SEND);
                send.setType("application/pdf");
                send.putExtra(Intent.EXTRA_STREAM, uri);
                if (title != null && !title.isEmpty()) {
                    send.putExtra(Intent.EXTRA_SUBJECT, title);
                    send.putExtra(Intent.EXTRA_TITLE, title);
                }
                send.setClipData(android.content.ClipData.newRawUri(f.getName(), uri));
                send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                try {
                    startActivity(Intent.createChooser(send, "PDF 보내기"));
                } catch (ActivityNotFoundException e) {
                    Toast.makeText(MainActivity.this, "보낼 수 있는 앱이 없어요", Toast.LENGTH_SHORT).show();
                }
            });
        }

        /** 백업 파일 등: 조각으로 받은 파일을 다운로드/spine 10 폴더에 바로 저장 */
        @JavascriptInterface
        public void saveDownload(String mime) {
            final File f = shareFile;
            boolean ok = shareOut != null;
            try { if (shareOut != null) shareOut.close(); } catch (IOException e) { ok = false; }
            shareOut = null;
            if (!ok || f == null) {
                handler.post(() -> Toast.makeText(MainActivity.this, "파일을 준비하지 못했어요", Toast.LENGTH_SHORT).show());
                return;
            }
            new Thread(() -> {
                String msg;
                try {
                    msg = "저장했어요: " + Net.saveToDownloads(MainActivity.this, f, f.getName(), mime);
                } catch (Exception e) {
                    msg = "저장하지 못했어요";
                }
                final String m = msg;
                handler.post(() -> Toast.makeText(MainActivity.this, m, Toast.LENGTH_LONG).show());
            }).start();
        }

        /** 💾 저장: 보내기와 같은 방식으로 받은 파일을, 사용자가 고른 폴더·이름으로 저장 */
        @JavascriptInterface
        public void saveAsEnd() {
            final File f = shareFile;
            boolean ok = shareOut != null;
            try { if (shareOut != null) shareOut.close(); } catch (IOException e) { ok = false; }
            shareOut = null;
            if (!ok || f == null) {
                handler.post(() -> Toast.makeText(MainActivity.this, "저장할 파일을 준비하지 못했어요", Toast.LENGTH_SHORT).show());
                return;
            }
            handler.post(() -> {
                saveSrc = f;
                Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("application/pdf");
                i.putExtra(Intent.EXTRA_TITLE, f.getName());
                try {
                    startActivityForResult(i, SAVE_REQ);
                } catch (ActivityNotFoundException e) {
                    saveSrc = null;
                    Toast.makeText(MainActivity.this, "저장 창을 열 수 없어요", Toast.LENGTH_SHORT).show();
                }
            });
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
