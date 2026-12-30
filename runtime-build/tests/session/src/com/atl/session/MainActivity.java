package com.atl.session;

import android.accounts.Account;
import android.accounts.AccountManager;
import android.app.Activity;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.os.Handler;
import android.provider.Settings;
import android.webkit.CookieManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** session: what an app needs to stay signed in, checked over two starts with the same data (run.sh). The first start
 * stores, the second must find it again. "SE RESULT <case> PASS|FAIL ..." per case, "SE DONE" at the end:
 *   id       Settings.Secure.ANDROID_ID is 16 hex digits and the same at the second start
 *   account  an account of AccountManager with its password, data and token; a removed one stays away, and so does the
 *            placeholder that addAccount answers with
 *   prefs    a settings file is whole at every moment while it is written (what a power cut would leave)
 *   cookie   CookieManager.setCookie: getCookie has it, as a browser would match, replace and expire it
 *   engine   those cookies reach the TV's engine before the app's page does, unseen by the app, once per start
 *   signin   Google's page asks for the account: the TV's browser takes the sign-in (fakerootd.py) and the page loads again
 *            in an engine with that browser's cookies; the browser is opened once
 *   origin   run.sh: a page of the app's own origin has the same address at both starts, or its localStorage is lost */
public class MainActivity extends Activity {
	static void result(String name, boolean ok, String s) {
		System.out.println("SE RESULT " + name + " " + (ok ? "PASS" : "FAIL") + " " + s);
	}

	static final Account ME = new Account("me@a.b", "com.atl.session");
	boolean second;
	SharedPreferences own;
	String seen = "";
	static final String SIGNIN = "https://accounts.google.com/v3/signin/identifier?continue=https%3A%2F%2Fshop.a.b%2F%3Fa%3D1&service=s";
	int signins;
	final CountDownLatch done = new CountDownLatch(1);

	@Override
	protected void onCreate(Bundle b) {
		super.onCreate(b);
		own = getSharedPreferences("own", 0);
		second = own.contains("id");
		final WebView web = new WebView(this);
		web.setWebViewClient(new WebViewClient() {
			@Override
			public void onPageFinished(WebView v, String u) {
				seen += u.replaceFirst("__atl/.*", "index.html") + " ";  // the stand-in does not follow the first redirect
				if (u.equals("https://shop.a.b/in"))
					v.loadUrl("https://shop.a.b/two");
				else if (u.equals("https://shop.a.b/two"))
					v.loadUrl("https://localhost/index.html");
				else if (!u.equals(SIGNIN)) {
					result("engine", seen.equals("https://shop.a.b/in https://shop.a.b/two https://localhost/index.html "), seen);
					v.loadUrl(SIGNIN);
				} else if (signins++ == 1) {
					String c = CookieManager.getInstance().getCookie("https://accounts.google.com/");
					result("signin", v.getProgress() > 0 && "NID=new; SID=new; LAST=new".equals(c), c);
					done.countDown();
				}
			}
			@Override
			public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
				return !"localhost".equals(r.getUrl().getHost()) ? null : new WebResourceResponse("text/html", "utf-8", new ByteArrayInputStream("<p>own".getBytes()));
			}
		});
		setContentView(web);
		new Handler().postDelayed(new Runnable() {
			public void run() {
				id();
				accounts();
				cookies();
				web.loadUrl("https://shop.a.b/in");
				new Thread() {
					public void run() {
						prefs();
						try {
							done.await(40, TimeUnit.SECONDS);
						} catch (InterruptedException e) {
						}
						System.out.println("SE DONE");
					}
				}.start();
			}
		}, 500);
	}

	void id() {
		String id = Settings.Secure.getString(getContentResolver(), Settings.Secure.ANDROID_ID), was = own.getString("id", id);
		own.edit().putString("id", id).commit();
		result("id", id != null && id.matches("[0-9a-f]{16}") && id.equals(was), id + " was " + was);
	}

	void accounts() {
		AccountManager m = AccountManager.get(this);
		if (!second) {
			Bundle d = new Bundle();
			d.putString("k", "v");
			boolean added = m.addAccountExplicitly(ME, "pw", d), again = m.addAccountExplicitly(ME, "x", null);
			m.setUserData(ME, "k2", "v2");
			m.setAuthToken(ME, "t", "tok");
			m.addAccountExplicitly(new Account("gone", ME.type), null, null);
			boolean removed = m.removeAccountExplicitly(new Account("gone", ME.type));
			m.addAccount("com.other", null, null, null, null, null, null);
			result("account", added && !again && removed, "added=" + added + " again=" + again + " removed=" + removed);
			return;
		}
		Account[] a = m.getAccountsByType(ME.type);
		String s = a.length + " " + m.getPassword(ME) + " " + m.getUserData(ME, "k") + " " + m.getUserData(ME, "k2") + " " +
		           m.peekAuthToken(ME, "t") + " " + m.getAccountsByType("com.other").length;
		m.invalidateAuthToken(ME.type, "tok");
		s += " " + m.peekAuthToken(ME, "t");
		result("account", s.equals("1 pw v v2 tok 0 null") && a[0].equals(ME), s);
	}

	void cookies() {
		CookieManager m = CookieManager.getInstance();
		if (!second) {
			m.setCookie("https://shop.a.b/in", "sid=old; Path=/; HttpOnly");
			m.setCookie("https://shop.a.b/in", "sid=a=1; Path=/; HttpOnly");
			m.setCookie("https://shop.a.b/in", "all=2; Domain=a.b; Path=/; Secure; Max-Age=9999");
			m.setCookie("https://shop.a.b/in", "foreign=no; Domain=c.d; Path=/");
			m.setCookie("https://shop.a.b/in", "late=no; Path=/; Expires=Thu, 01 Jan 1970 00:00:00 GMT");
			m.setCookie("https://shop.a.b/in/x", "deep=3");
			m.setCookie("https://shop.a.b/in", "out=no; Path=/");
			m.setCookie("https://shop.a.b/in", "out=; Path=/; Max-Age=0");
			m.flush();
		}
		String s = m.getCookie("https://shop.a.b/") + " | " + m.getCookie("https://www.a.b/") + " | " + m.getCookie("http://www.a.b/") +
		           " | " + m.getCookie("https://shop.a.b/in/y");
		result("cookie", s.equals("sid=a=1; all=2 | all=2 | null | deep=3; sid=a=1; all=2"), s);
	}

	/* 300 writes against a reader of the file */
	void prefs() {
		final SharedPreferences p = getSharedPreferences("busy", 0);
		final StringBuilder big = new StringBuilder();
		for (int i = 0; i < 2000; i++)
			big.append("0123456789");
		p.edit().putString("big", big.toString()).commit();
		final boolean[] end = {false};
		Thread w = new Thread() {
			public void run() {
				for (int i = 0; i < 300; i++)
					p.edit().putInt("n", i).commit();
				end[0] = true;
			}
		};
		File f = new File(getDataDir(), "shared_prefs/busy.xml");
		int reads = 0, bad = 0;
		w.start();
		while (!end[0]) {
			reads++;
			try {
				FileInputStream in = new FileInputStream(f);
				byte[] b = new byte[40000];
				int n = 0;
				for (int k; (k = in.read(b, n, b.length - n)) > 0;)
					n += k;
				in.close();
				if (n < 20000 || !new String(b, 0, n, "UTF-8").trim().endsWith("</map>"))
					bad++;
			} catch (Exception e) {
				bad++;
			}
		}
		result("prefs", reads > 20 && bad == 0, reads + " reads, " + bad + " without a whole file (" + f + ")");
	}
}
