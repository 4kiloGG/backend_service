# Test plan for the first app release

For the 5 to 10 people who try the app before it is shared with students on Telegram. The team gives each tester a test account and helps during the test.

## Do these first, in this order

1. **Server.** Someone with access confirms that the database migrations are applied and that `ATTENDANCE_QR_SECRET` is set. Without them, check-in fails for everyone. They also set up email sending in Supabase (README, "Password reset emails"); without it, sign-up and password emails do not reach students.
2. **Test accounts.** An admin runs the [test account script](../operations.md#test-accounts): one admin, one course manager, one QR moderator and six students in two batches, each with its own password. Send each tester their own account in a private message. The admin account can see every student's data, so give it only to someone the team trusts.
3. **Test data.** An admin sets the semester dates and creates a course called "TEST". A course manager then adds a run, an offering that meets today, and a published week.
4. **Install** the app on at least two Android phones: one to show the QR code and one to scan it.
5. **Run the tests below.** Write down every failure using the form at the end.

## Must pass before sharing

Any failure here stops the release.

| # | Who | Do this | What should happen |
| --- | --- | --- | --- |
| 1 | New student | Sign up with an AAU student email (`name.ugr-1234-16@aau.edu.et`), open the link in the email, log in | "Account Pending Approval" is shown |
| 2 | Admin | Approve that student in Pending User Approvals | The student gets in and is asked to complete their profile |
| 3 | Student | Close the app completely and open it again | Still signed in |
| 4 | Two people, one phone | Sign out, then the second person signs in | Only the second person's name, courses and notifications are shown |
| 5 | Student | Register for the TEST course by scanning its registration QR | The course appears in My Courses |
| 6 | Student | Scan the offering QR during the meeting | Checked in, and the week shows as attended |
| 7 | Student | Scan a photo of that QR a few minutes later | Refused |
| 8 | Student in another batch | Scan the same offering QR | "Not Registered" |
| 9 | Student | Scan an event QR while the event is on | Checked in |
| 10 | Course manager, then QR moderator | Mark a student of the TEST course by hand, then undo it | Only registered students are listed; the record appears, then disappears |
| 11 | Everyone | Press the phone's back button while the scanner or a QR code is open | It closes, and the app stays open |
| 12 | Student | Tap Forgot Password?, type the code from the email and choose a new password | The old password stops working, the new one works |
| 13 | Student | Get a notification with the app closed, and tap it | It arrives and opens the right screen |

## Should pass

Failures here are fixed soon, but do not stop the release.

- Play a course recording, pause it, and move forward and back.
- Take a week's quiz. The score and the pass mark are shown as percentages.
- Write a forum post, comment and reaction.
- Ask for a family, and have an admin approve it.
- Turn on Dark Mode and open every tab.
- Fill in long forms with the keyboard open; no field or button stays hidden.
- Turn off the internet, open a list, turn it on again and retry.
- Create a report as PDF and open it; Amharic names must be readable.

## Reporting a problem

> **Phone and Android version:**
> **Account role:** student / course manager / moderator / admin
> **What I did:**
> **What I expected:**
> **What happened:** (add a screenshot)
> **Date and time:**

Remove passwords and QR codes from screenshots. When testing ends, delete the TEST course and test event, and [disable the test accounts](../operations.md#change-a-role-or-disable-an-account).
