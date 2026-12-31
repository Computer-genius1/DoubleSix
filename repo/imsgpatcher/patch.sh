#!/bin/bash
# iMessage Patcher. GPL-2.0-or-later. Both the postinst (turns SMS off) and the prerm (turns it on again): dpkg says which in $1.
set -e
F=/System/Library/CoreServices/SpringBoard.app/N61AP.plist   # what SpringBoard says an iPhone 6 can do
case "$1" in configure|abort-remove) to=false;; remove) to=true;; *) exit 0;; esac
now() { sed -n '/<key>sms<\/key>/{n;p;}' "$1"; }
if now "$F" | grep -q "<$to/>"; then exit 0; fi

cp -p "$F" "$F.new"   # keeps the owner and mode; the real file is only replaced by a finished one
sed '/<key>sms<\/key>/{n;s/<[a-z]*\/>/<'$to'\/>/;}' "$F" > "$F.new"
if ! now "$F.new" | grep -q "<$to/>"; then
    rm -f "$F.new"; echo "iMessage Patcher: the SMS setting was not found in $F. Nothing was changed."
    if [ $to = true ]; then exit 0; else exit 1; fi   # it can always be removed
fi
mv -f "$F.new" "$F"

cydia=($CYDIA)   # Cydia's "Restart SpringBoard" button; its number is where to ask for it
if [ -n "$CYDIA" ]; then eval "echo finish:restart >&${cydia[0]}"; else echo "Respring to apply this: killall SpringBoard"; fi
