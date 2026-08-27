#!/bin/bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" &> /dev/null && pwd)"
cd "$DIR"

export PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
export LANG=en_US.UTF-8

# Provide full paths if virtual environments are used or rely on system python3
python3 nutana_researcher.py >> nutana_cron.log 2>&1

# Notify on Mac
osascript -e 'display notification "Nutana Alpha Report is ready. Top 10 stocks analyzed!" with title "Nutana Alpha" sound name "Glass"'

# Notify on iPhone via Apple Reminders (Instant iCloud Sync)
osascript -e 'tell application "Reminders"
    set newList to list "Reminders"
    make new reminder at end of reminders of newList with properties {name:"📈 Nutana Alpha Report Ready! Top 10 Stocks Analyzed.", remind me date:current date}
end tell' >/dev/null 2>&1 || true

# iMessage Notification (Optional, requires APPLE_ID_CONTACT in .env)
if [ -f "$DIR/.env" ]; then
    source "$DIR/.env"
    if [ -n "$APPLE_ID_CONTACT" ]; then
        osascript -e "tell application \"Messages\" to send \"📈 Nutana Alpha Report is ready! Stocks analyzed for today's market based on volume surge, chatter, and institutional stake.\" to participant \"$APPLE_ID_CONTACT\"" >/dev/null 2>&1 || true
    fi
fi
