# The Android app is shared as an APK on Telegram

The members already use Telegram, and store releases need paid accounts, a privacy policy, account deletion and a newer Expo version. For now the team builds an APK and posts it in the group. iPhone users will get a separate Telegram mini app later, because iPhones can't install an app from a file.

## Consequences

- Phones don't update by themselves, so people will use old versions for a long time. The API must keep working with them: add fields, don't rename or remove them.
- Every APK must come from the same Expo project, because Android refuses an update signed with another key.
- If a store release is decided later, the store work listed in the handoff has to be done first.
