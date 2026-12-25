-- Research Desk Notifier: shows notifications in Research Desk's name and with its icon.
-- macOS attributes a notification to the app that posts it. A plain osascript notification shows Script Editor's
-- icon, and the main app cannot use the notification system without an Apple-signed certificate, so the installer
-- builds this small applet next to the data (~/.research-desk) with the Research Desk icon.
-- The server writes each notification as notify-<id>.txt in this app's folder (title on the first line, the message
-- after it), then opens this app, which shows and removes every waiting file.
on run
	set here to do shell script "dirname " & quoted form of (POSIX path of (path to me))
	try
		set waiting to paragraphs of (do shell script "ls " & quoted form of here & "/notify-*.txt 2>/dev/null || true")
	on error
		return
	end try
	repeat with f in waiting
		if (f as text) is not "" then
			try
				set txt to do shell script "cat " & quoted form of (f as text) & "; rm -f " & quoted form of (f as text)
				set ps to paragraphs of txt
				if (count of ps) > 0 then
					set t to item 1 of ps
					set b to ""
					if (count of ps) > 1 then
						set AppleScript's text item delimiters to " "
						set b to (items 2 thru -1 of ps) as text
						set AppleScript's text item delimiters to ""
					end if
					display notification b with title t
				end if
			end try
		end if
	end repeat
	delay 0.5
end run
