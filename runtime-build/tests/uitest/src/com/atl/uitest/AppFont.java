package com.atl.uitest;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.util.Base64;
import android.util.Log;
import android.view.View;
import android.widget.ImageView;
import android.widget.TextView;
import java.io.File;
import java.io.FileOutputStream;

/* A font of the app itself, as icon fonts are: its only letter, U+E000, is a square from 0.1 to 0.9 of the text size,
 * standing on the baseline. No other font has it. */
final class AppFont {
	static final String FONT =
		"AAEAAAAKAIAAAwAgT1MvMiWnNxQAAAEoAAAAYGNtYXAADOBTAAABkAAAADRnbHlmJDW7+wAAAcwAAAAaaGVhZDGssDIAAACsAAAANmhoZWEH0g" +
		"OGAAAA5AAAACRobXR4BEwAAAAAAYgAAAAGbG9jYQANAAAAAAHEAAAABm1heHAABAAGAAABCAAAACBuYW1laxS+aQAAAegAAABvcG9zdAADAAAA" +
		"AAJYAAAAIAABAAAAAQAAv94Rrl8PPPUAAwPoAAAAAOdXNhkAAAAA51c2GQBkAAADhAMgAAAAAwACAAAAAAAAAAEAAAPo/zgAAAPoAGQAZAOEAA" +
		"EAAAAAAAAAAAAAAAAAAAABAAEAAAACAAQAAQAAAAAAAgAAAAAAAAAAAAAAAAAAAAAAAwPoAZAABQAEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
		"AAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAPz8/PwAA4ADgAAPoAAAAAAPoAMgAAAAAAAAAAAAAAAAAAAAgAAAD6AAAAGQAAAAAAAIAAAADAAAAFA" +
		"ADAAEAAAAUAAQAIAAAAAQABAABAADgAP//AADgAP//IAEAAQAAAAAAAAAAAA0AAAABAGQAAAOEAyAAAwAAMxEhEWQDIAMg/OAAAAAAAAAEADYA" +
		"AQAAAAAAAQAMAAAAAQAAAAAAAgAHAAwAAwABBAkAAQAYABMAAwABBAkAAgAOACtVaXRlc3QgQmxvY2tSZWd1bGFyAFUAaQB0AGUAcwB0ACAAQg" +
		"BsAG8AYwBrAFIAZQBnAHUAbABhAHIAAAMAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=";
	static final String LETTER = "\ue000";

	/* text on a canvas, 200 px high */
	static final class Letter extends View {
		final Paint p = new Paint();
		Letter(Context c, Typeface f) { super(c); p.setTypeface(f); p.setTextSize(200); p.setColor(Color.GREEN); }
		@Override protected void onDraw(Canvas c) { c.drawColor(Color.RED); c.drawText(LETTER, 0, 180, p); }
	}

	/* an icon that draws its letter in its own size, whatever its bounds are */
	static final class Icon extends Drawable {
		final Paint p = new Paint();
		Icon(Typeface f) { p.setTypeface(f); p.setTextSize(400); p.setColor(Color.GREEN); }
		@Override public int getIntrinsicWidth() { return 400; }
		@Override public int getIntrinsicHeight() { return 400; }
		@Override public void draw(Canvas c) { c.drawText(LETTER, 0, 360, p); }
		@Override public void setAlpha(int a) {}
		@Override public void setColorFilter(ColorFilter f) {}
		@Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
	}

	static void start(MainActivity a) {
		Typeface f = null;
		try {
			File file = new File(a.getCacheDir(), "block.ttf");
			try (FileOutputStream out = new FileOutputStream(file)) {
				out.write(Base64.decode(FONT, Base64.DEFAULT));
			}
			f = Typeface.createFromFile(file);
		} catch (java.io.IOException e) {
			Log.e(MainActivity.T, "font", e);
		}
		a.root.addView(new Letter(a, f), a.at(0, 40, 200, 200));
		a.tile("letter-on-canvas", 0, 40, 200, 200, Color.GREEN);

		TextView t = new TextView(a);
		t.setTypeface(f);
		t.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, 200);
		t.setTextColor(Color.GREEN);
		t.setBackgroundColor(Color.RED);
		t.setText(LETTER);
		a.root.addView(t, a.at(240, 40, 200, 300));
		a.tile("letter-in-textview", 240, 40, 200, 240, Color.GREEN);

		ImageView i = new ImageView(a);
		i.setBackgroundColor(Color.RED);
		i.setImageDrawable(new Icon(f));
		a.root.addView(i, a.at(480, 40, 200, 200));
		a.tile("icon-is-scaled", 480 + 60, 40 + 60, 200, 200, Color.GREEN); /* near the letter's lower right corner */

		Paint p = new Paint();
		p.setTypeface(f);
		p.setTextSize(200);
		Rect r = new Rect();
		p.getTextBounds(LETTER, 0, 1, r);
		Log.i(MainActivity.T, "bounds " + r + " width " + p.measureText(LETTER));
		boolean ok = Math.abs(r.left - 20) <= 2 && Math.abs(r.right - 180) <= 2 && Math.abs(r.top + 160) <= 2 && Math.abs(r.bottom) <= 2;
		a.root.addView(ViewEvents.color(a, ok), a.at(720, 40, 200, 200));
		a.tile("bounds-are-the-drawn-shape", 720, 40, 200, 200, Color.GREEN);
	}
}
