package kr.spinedaily.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

/** 도서관·PubMed·출판사 페이지를 여는 앱 안 브라우저. 로그인 쿠키를 앱 전체가 함께 씀 */
public class BrowserActivity extends Activity {
    // 도서관 화면 상단 글자로 로그인 여부 판단 (사이트 확인 스크립트와 같은 규칙)
    static final String JUDGE = "(function(){ function scan(d,out){try{var els=d.querySelectorAll('a,button,span,li,input,img,div,p,strong,em'); for(var i=0;i<els.length;i++){var e=els[i],v=[]; if(e.tagName==='INPUT')v.push(e.value||'');if(e.tagName==='IMG')v.push(e.alt||''); v.push(e.getAttribute('title')||'',e.getAttribute('aria-label')||'');if(e.children.length<4)v.push(e.textContent||''); for(var k=0;k<v.length;k++){var y=String(v[k]).replace(/\\s+/g,'');if(y&&y.length<14)out.push(y)}} var f=d.querySelectorAll('iframe');for(var j=0;j<f.length;j++){try{scan(f[j].contentDocument,out)}catch(x){}}}catch(x){}return out} var t=scan(document,[]);function hit(re){for(var i=0;i<t.length;i++)if(re.test(t[i]))return true;return false} if(hit(/^(로그아웃|logout|log-?out|signout|sign-?out)$/i))return 'in'; if(hit(/^(로그인|login|log-?in|signin|sign-?in)$/i))return 'out';return '';})()";

    private WebView web;
    private TextView title;
    private ProgressBar bar;

    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    private TextView button(String text) {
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

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#0f172a"));

        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setBackgroundColor(Color.parseColor("#0f172a"));
        top.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(50)));

        TextView close = button("✕ 닫기");
        close.setTypeface(Typeface.DEFAULT_BOLD);
        close.setOnClickListener(v -> closeAfterCheck());
        title = new TextView(this);
        title.setTextColor(Color.parseColor("#cbd5e1"));
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        title.setSingleLine(true);
        title.setEllipsize(TextUtils.TruncateAt.END);
        title.setGravity(Gravity.CENTER_VERTICAL);
        title.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
        TextView ext = button("↗");
        ext.setContentDescription("다른 브라우저로 열기");
        ext.setOnClickListener(v -> {
            String u = web.getUrl();
            if (u == null) return;
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(u)));
            } catch (Exception e) {
                Toast.makeText(this, "열 수 없어요", Toast.LENGTH_SHORT).show();
            }
        });
        top.addView(close);
        top.addView(title);
        top.addView(ext);

        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(3)));
        bar.setMax(100);

        web = new WebView(this);
        web.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        root.addView(top);
        root.addView(bar);
        root.addView(web);
        setContentView(root);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setSupportMultipleWindows(false);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setAllowFileAccess(false);
        s.setUserAgentString(Net.cleanUA(s.getUserAgentString()));
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);

        web.setWebViewClient(new WebViewClient() {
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
                    Toast.makeText(BrowserActivity.this, "열 수 없는 주소예요", Toast.LENGTH_SHORT).show();
                }
                return true;
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                CookieManager.getInstance().flush();
                Uri u = Uri.parse(url);
                if (u.getHost() != null && Net.isLibHost(u.getHost())) {
                    // 상단 메뉴가 늦게 그려질 수 있어 0.3초·1.5초·4초 뒤 다시 확인 (마지막 결과가 남음)
                    for (int d : new int[]{300, 1500, 4000}) {
                        v.postDelayed(() -> {
                            if (isFinishing()) return;
                            v.evaluateJavascript(JUDGE, val -> {
                                if (val == null) return;
                                if (val.contains("in")) {
                                    if (Net.prefs(BrowserActivity.this).getInt("lib_on", 0) != 1)
                                        Toast.makeText(BrowserActivity.this, "✓ 도서관 로그인 확인됨", Toast.LENGTH_SHORT).show();
                                    Net.saveLogin(BrowserActivity.this, Boolean.TRUE);
                                    Net.prefs(BrowserActivity.this).edit().putLong("lib_seen_in", System.currentTimeMillis()).apply();
                                } else if (val.contains("out")) Net.saveLogin(BrowserActivity.this, Boolean.FALSE);
                            });
                        }, d);
                    }
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onReceivedTitle(WebView v, String t) {
                title.setText(t);
            }

            @Override
            public void onProgressChanged(WebView v, int p) {
                bar.setProgress(p);
                bar.setVisibility(p >= 100 ? View.INVISIBLE : View.VISIBLE);
            }
        });
        // PDF 받기: 앱 안 로그인 그대로 받아서 다운로드/spine 10에 저장
        web.setDownloadListener((url, ua, cd, mime, len) -> {
            if (url.startsWith("blob:") || url.startsWith("data:")) {
                Toast.makeText(this, "이 사이트는 앱 안에서 바로 받을 수 없어요. ↗ 버튼으로 다른 브라우저에서 받아 주세요.", Toast.LENGTH_LONG).show();
                return;
            }
            Toast.makeText(this, "받는 중…", Toast.LENGTH_SHORT).show();
            Net.download(getApplicationContext(), url, s.getUserAgentString(), web.getUrl(), cd, mime,
                    (msg, pdf) -> runOnUiThread(() -> {
                        Toast.makeText(getApplicationContext(), msg, Toast.LENGTH_LONG).show();
                        if (pdf) finish();   // 받은 뒤 앱 화면으로 돌아가 논문에 붙임
                    }));
        });

        if (saved != null) web.restoreState(saved);
        else {
            String url = getIntent().getStringExtra("url");
            web.loadUrl(url == null ? Net.LIB : url);
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    protected void onPause() {
        CookieManager.getInstance().flush();
        super.onPause();
    }

    /** 도서관 화면이면 닫기 전에 지금 상단 글자를 한 번 더 읽고 닫음 */
    private void closeAfterCheck() {
        String url = web.getUrl();
        Uri u = url == null ? null : Uri.parse(url);
        if (u == null || u.getHost() == null || !Net.isLibHost(u.getHost())) { finish(); return; }
        web.evaluateJavascript(JUDGE, val -> {
            if (val != null && val.contains("in")) {
                Net.saveLogin(this, Boolean.TRUE);
                Net.prefs(this).edit().putLong("lib_seen_in", System.currentTimeMillis()).apply();
            }
            else if (val != null && val.contains("out")) Net.saveLogin(this, Boolean.FALSE);
            CookieManager.getInstance().flush();
            finish();
        });
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else closeAfterCheck();
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.stopLoading();
            web.destroy();
        }
        super.onDestroy();
    }
}
