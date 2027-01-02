# Account status is checked on every request

A student's access token stays valid after an admin disables the account, so checking the status only at login would leave that student inside until the token expired. We check the role and account status on every request that needs sign-in (`security/authz.py`) and remember the answer for 5 minutes, which keeps most requests from needing an extra database read. We chose this over putting the role in the token, because a token can't be changed once it is issued.

## Consequences

- Approving, disabling or graduating someone through the API works on their next request: the code calls `invalidate_user_cache`. New code that changes a role or status must do the same.
- The memory belongs to one server process. Running several would need a shared one.
- A few paths stay open to accounts that aren't active: `/auth/*` and the person's own profile. Graduates may also make any reading request, except listing open runs.
