package kr.spinedaily.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.nio.charset.StandardCharsets;

/**
 * 앱 안 업데이트 안내: GitHub Releases의 version.json을 보고 새 버전이 있으면 알려 줌.
 * '업데이트'를 누르면 새 APK를 받아 안드로이드 설치 화면을 바로 엶 (설치 확인은 사용자가 한 번 누름).
 */
final class Updater {
    static final String BASE = "https://github.com/DonghunKim205/spine-daily/releases/latest/download/";
    static final long EVERY = 6 * 60 * 60 * 1000L;   // 6시간에 한 번만 확인

    private Updater() {}

    static long myVersion(Activity a) {
        try {
            return a.getPackageManager().getPackageInfo(a.getPackageName(), 0).getLongVersionCode();
        } catch (Exception e) {
            return 0;
        }
    }

    /** 앱을 열 때 호출. force=true면 시간 간격 무시 (사용자가 직접 확인 누를 때) */
    static void check(Activity a, boolean force) {
        SharedPreferences p = Net.prefs(a);
        long now = System.currentTimeMillis();
        if (!force && now - p.getLong("upd_checked", 0) < EVERY) return;
        p.edit().putLong("upd_checked", now).apply();
        Handler ui = new Handler(Looper.getMainLooper());
        new Thread(() -> {
            HttpURLConnection c = null;
            try {
                c = Net.open(BASE + "version.json?t=" + now, null, null);
                if (c.getResponseCode() != 200) throw new Exception("HTTP " + c.getResponseCode());
                String body = new String(Net.readAll(c.getInputStream(), 64 * 1024), StandardCharsets.UTF_8);
                JSONObject j = new JSONObject(body);
                long latest = j.optLong("versionCode", 0);
                String name = j.optString("versionName", String.valueOf(latest));
                long mine = myVersion(a);
                p.edit().putLong("upd_latest", latest).putString("upd_name", name).apply();
                ui.post(() -> {
                    if (a.isFinishing()) return;
                    if (a instanceof MainActivity) ((MainActivity) a).pushUpdate();   // 첫 화면 업데이트 버튼
                    if (latest > mine) {
                        if (!force && p.getLong("upd_skip", 0) == latest && now - p.getLong("upd_skip_t", 0) < 24 * 3600 * 1000L) return;
                        ask(a, latest, name);
                    } else if (force) {
                        Toast.makeText(a, "최신 버전이에요 (" + name + ")", Toast.LENGTH_SHORT).show();
                    }
                });
            } catch (Exception e) {
                if (force) ui.post(() -> Toast.makeText(a, "업데이트를 확인하지 못했어요", Toast.LENGTH_SHORT).show());
            } finally {
                if (c != null) c.disconnect();
            }
        }).start();
    }

    private static void ask(Activity a, long code, String name) {
        new AlertDialog.Builder(a)
                .setTitle("새 버전이 있어요")
                .setMessage("Spine Daily 10 " + name + "\n지금 업데이트할까요? 즐겨찾기와 PDF는 그대로 남아요.")
                .setPositiveButton("업데이트", (d, w) -> download(a))
                .setNegativeButton("나중에", (d, w) -> Net.prefs(a).edit()
                        .putLong("upd_skip", code).putLong("upd_skip_t", System.currentTimeMillis()).apply())
                .show();
    }

    static void download(Activity a) {
        Toast.makeText(a, "새 버전을 받는 중…", Toast.LENGTH_LONG).show();
        Handler ui = new Handler(Looper.getMainLooper());
        new Thread(() -> {
            HttpURLConnection c = null;
            File f = new File(SharedFiles.dir(a), "spine-daily-10.apk");
            try {
                c = Net.open(BASE + "spine-daily-10.apk?t=" + System.currentTimeMillis(), null, null);
                if (c.getResponseCode() != 200) throw new Exception("HTTP " + c.getResponseCode());
                try (InputStream in = c.getInputStream(); OutputStream out = new FileOutputStream(f)) {
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                }
                ui.post(() -> install(a, f));
            } catch (Exception e) {
                ui.post(() -> Toast.makeText(a, "받지 못했어요. 잠시 뒤 다시 해 주세요", Toast.LENGTH_LONG).show());
            } finally {
                if (c != null) c.disconnect();
            }
        }).start();
    }

    private static void install(Activity a, File f) {
        Uri uri = SharedFiles.uriFor(f);
        Intent i = new Intent(Intent.ACTION_VIEW);
        i.setDataAndType(uri, "application/vnd.android.package-archive");
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            if (!a.getPackageManager().canRequestPackageInstalls()) {
                Toast.makeText(a, "처음 한 번만: 'Spine Daily 10'의 앱 설치 허용을 켜 주세요", Toast.LENGTH_LONG).show();
            }
            a.startActivity(i);   // 허용이 꺼져 있으면 안드로이드가 설정으로 안내함
        } catch (Exception e) {
            Toast.makeText(a, "설치 화면을 열 수 없어요", Toast.LENGTH_LONG).show();
        }
    }
}
