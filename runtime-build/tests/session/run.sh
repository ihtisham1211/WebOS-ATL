#!/bin/sh
# run.sh RUNTIME APK (in the harness): session.apk twice on the same data, with linktest's stand-in for the TV's web engine
RT=$1; APK=$2; D=93; H=/tmp/se; F=$(dirname "$0")/../linktest/fakecbe.py; rm -rf $H; mkdir -p $H/app $H/home $H/data $H/cbe/user-data
pgrep -f "Xvfb :$D " >/dev/null || { rm -f /tmp/.X$D-lock /tmp/.X11-unix/X$D; setsid Xvfb :$D -screen 0 1920x1080x24 >/dev/null 2>&1 </dev/null & sleep 2; }
cp "$APK" $H/app/app.apk; cp "$F" $H/fakecbe.py; chmod +x $H/fakecbe.py; touch /usr/lib/libcbe.so
python3 -B "$(dirname "$0")/fakerootd.py" $H/root $H/root.log & FR=$!
bad=0; [ -s "$H/app/app.apk" ] || exit 1
for i in 1 2; do
	env -u WAYLAND_DISPLAY DISPLAY=:$D GDK_BACKEND=x11 HOME=$H/home ANDROID_APP_DATA_DIR=$H/data GSK_RENDERER=cairo ATL_GL=sw ATL_IS_TELEVISION=1 \
		ATL_DENSITY=160 GIO_EXTRA_MODULES= ATL_WEBVIEW_ENGINE=lg ATL_CBE_EXE=$H/fakecbe.py ATL_CBE_DATA=$H/cbe ATL_CBE_GROUP=session ATL_ROOTD=$H/root \
		timeout -s KILL 100 sh "$RT/AppRun" -w 1920 -h 1080 $H/app/app.apk > $H/app$i.log 2>&1 &
	n=0; while [ $n -lt 95 ] && ! grep -aq "SE DONE" $H/app$i.log 2>/dev/null; do sleep 1; n=$((n+1)); done; sleep 1
	pkill -KILL -f "[t]mp/se/app/app.apk"; pkill -KILL -f "[t]mp/se/fakecbe.py"; sleep 1
	tr -cd '[:print:]\n' < $H/app$i.log | grep "SE RESULT\|no server for" | sed "s/^.*SE RESULT/start $i:/" | cut -c1-200
	bad=$((bad + $(grep -a -c "SE RESULT.*FAIL" $H/app$i.log))); [ "$(grep -a -c "SE RESULT.*PASS" $H/app$i.log)" -ge 6 ] || bad=$((bad+1))
	eval "o$i='$(grep -a -o 'through http://127.0.0.1:[0-9]*' $H/app$i.log | head -1)'"
done
rm -f /usr/lib/libcbe.so; kill $FR
# what the engine was told: a page of the site, the cookies there, then no more of it; at the second start those without an expiry date again
want='load https://shop.a.b/robots.txt|js sid deep all late out|load https://shop.a.b/two|load http://127.0.0.1|SIGN|quit|SIGN|load https://shop.a.b/robots.txt|js sid deep|load https://shop.a.b/two|load http://127.0.0.1|SIGN|quit|SIGN|'
got=$(grep "cmd load\|cmd quit\|cmd js /.private" $H/cbe/cbe.log | python3 -c '
import re, sys
for l in sys.stdin:
    c = re.findall(r"document.cookie=\"(\w+)=", l)
    print("js " + " ".join(k for k in ("sid", "deep", "all", "late", "out") if k in c) if "cmd js" in l else re.sub(r"load \S+google\S+", "SIGN", re.sub(r"(127.0.0.1).*", r"\1", l.split("cmd ")[1].strip())), end="|")')
[ "$got" = "$want" ] && echo "orders PASS" || { echo "orders FAIL $got"; bad=$((bad+1)); }
ask='browser https://accounts.google.com/ServiceLogin?continue=https%3A%2F%2Fshop.a.b%2F%3Fa%3D1&service=s end'
[ "$(cat $H/root.log)" = "$(printf '%s\n%s' "$ask" "$ask")" ] && echo "browser PASS" || { echo "browser FAIL $(cat $H/root.log)"; bad=$((bad+1)); }
[ -e $H/cbe/owner.shown.front ] && [ ! -e $H/cbe/owner.shown.away ] && echo "window PASS" || { echo "window FAIL $(ls $H/cbe)"; bad=$((bad+1)); }
[ -n "$o1" ] && [ "$o1" = "$o2" ] && echo "origin PASS $o1" || { echo "origin FAIL '$o1', then '$o2'"; bad=$((bad+1)); }
[ $bad = 0 ] && echo "ALL PASS" || { echo "FAIL ($bad)"; exit 1; }
