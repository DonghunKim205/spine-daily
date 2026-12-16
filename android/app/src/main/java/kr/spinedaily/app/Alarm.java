package kr.spinedaily.app;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;

import java.util.Calendar;

/** 매일 정한 시간에 "새 논문 10개가 추가되었습니다" 알림 (휴대폰 안에서 울림, 서버 필요 없음) */
public class Alarm extends BroadcastReceiver {
    static final String CHANNEL = "daily";
    static final String ACTION = "kr.spinedaily.app.DAILY";

    static SharedPreferences p(Context c) { return Net.prefs(c); }

    static boolean on(Context c) { return p(c).getBoolean("alarm_on", false); }
    static int hour(Context c) { return p(c).getInt("alarm_h", 7); }
    static int minute(Context c) { return p(c).getInt("alarm_m", 30); }
    static boolean weekdays(Context c) { return p(c).getBoolean("alarm_wk", false); }

    static void save(Context c, boolean on, int h, int m, boolean wk) {
        p(c).edit().putBoolean("alarm_on", on).putInt("alarm_h", h).putInt("alarm_m", m).putBoolean("alarm_wk", wk).apply();
        schedule(c);
    }

    private static PendingIntent pending(Context c) {
        Intent i = new Intent(c, Alarm.class).setAction(ACTION);
        return PendingIntent.getBroadcast(c, 1, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** 다음 알림 시각 (평일만이면 토·일 건너뜀) */
    static long next(Context c) {
        Calendar t = Calendar.getInstance();
        t.set(Calendar.SECOND, 0);
        t.set(Calendar.MILLISECOND, 0);
        t.set(Calendar.HOUR_OF_DAY, hour(c));
        t.set(Calendar.MINUTE, minute(c));
        if (t.getTimeInMillis() <= System.currentTimeMillis() + 5000) t.add(Calendar.DAY_OF_YEAR, 1);
        if (weekdays(c)) {
            while (t.get(Calendar.DAY_OF_WEEK) == Calendar.SATURDAY || t.get(Calendar.DAY_OF_WEEK) == Calendar.SUNDAY)
                t.add(Calendar.DAY_OF_YEAR, 1);
        }
        return t.getTimeInMillis();
    }

    static void schedule(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        am.cancel(pending(c));
        if (!on(c)) return;
        // 절전 모드에서도 울리도록 (몇 분 정도 늦을 수 있음)
        am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, next(c), pending(c));
    }

    static void channel(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null || nm.getNotificationChannel(CHANNEL) != null) return;
        NotificationChannel ch = new NotificationChannel(CHANNEL, "오늘의 논문 알림", NotificationManager.IMPORTANCE_DEFAULT);
        ch.setDescription("매일 새 척추 논문 10편이 올라오면 알려 드려요");
        nm.createNotificationChannel(ch);
    }

    static void show(Context c) {
        channel(c);
        Intent open = new Intent(c, MainActivity.class).putExtra("open", "today.html")
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pi = PendingIntent.getActivity(c, 2, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification n = new Notification.Builder(c, CHANNEL)
                .setSmallIcon(R.drawable.ic_stat_paper)
                .setContentTitle("Spine Daily 10")
                .setContentText("새 논문 10개가 추가되었습니다.")
                .setContentIntent(pi)
                .setAutoCancel(true)
                .build();
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        try {
            if (nm != null) nm.notify(10, n);
        } catch (SecurityException ignored) { }   // 알림 권한이 꺼져 있으면 조용히 넘어감
    }

    @Override
    public void onReceive(Context c, Intent intent) {
        String a = intent.getAction();
        if (ACTION.equals(a)) show(c);
        schedule(c);   // 다음 날 알림 다시 예약 (재부팅·앱 업데이트 뒤에도)
    }
}
