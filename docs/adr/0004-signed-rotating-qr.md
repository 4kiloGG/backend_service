# Attendance QR codes are signed and change every 20 seconds

The first QR codes held only the Offering's id and never changed, so one photo sent to a group chat checked in people who weren't there. A code now names its target and a 20-second time slot, and is signed with a secret only the server knows. It is accepted in its own slot and the next one, so it works for 20 to 40 seconds. We chose this over storing one-time codes in the database because nothing has to be written or cleaned up, and over checking location because that needs another permission and is easy to fake.

## Consequences

- The phone showing the QR must be online, because it fetches a new code for each slot.
- `ATTENDANCE_QR_SECRET` must be set in production; the server refuses to start without it. Changing it makes codes on screen invalid until they refresh.
- Someone at the meeting can still send a code to a friend who scans it within seconds. We accept that.
- Registration codes (`run:<id>`) are not signed and don't expire: registering is open to the whole Batch anyway, and the code stops working when the Run closes.
