# 401 is only for a refused sign-in, never for an outage

The app signs the user out when the API answers 401 and the token can't be renewed. Errors while reaching Supabase used to answer 401 too, so a short outage could have signed out everyone at once. We answer 401 only when Supabase refuses the token or password, and 503 when Supabase can't be reached, limits us or fails.

## Consequences

- New code that talks to Supabase Auth must separate the two cases (`AuthUnavailable` in `utils/jwt.py`).
- The app keeps people signed in on a 503 or a lost connection and lets them try again.
