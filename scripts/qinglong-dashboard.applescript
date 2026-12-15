on run
    set label to "com.laoniu.qinglong-dashboard"
    set homePath to POSIX path of (path to home folder)
    set plistPath to homePath & "Library/LaunchAgents/" & label & ".plist"
    set uidText to do shell script "id -u"

    try
        do shell script "launchctl print gui/" & uidText & "/" & label & " >/dev/null 2>&1 || launchctl bootstrap gui/" & uidText & " " & quoted form of plistPath
    end try
    try
        do shell script "launchctl kickstart gui/" & uidText & "/" & label & " >/dev/null 2>&1"
    end try

    repeat 12 times
        try
            do shell script "curl -fsS --max-time 1 http://127.0.0.1:8765/health >/dev/null 2>&1"
            exit repeat
        on error
            delay 0.5
        end try
    end repeat

    open location "http://127.0.0.1:8765"
end run
