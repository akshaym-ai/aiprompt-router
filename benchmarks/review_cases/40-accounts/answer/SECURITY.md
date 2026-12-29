# Security rules

- Passwords are at least 10 characters. Never store a password or a token as it is, only its hash.
- A session lasts 12 hours. Every call that takes a session token must check it.
- When someone's password or role changes, all their open sessions end at once.
- An account must never be left without at least one admin somewhere in the system: the last admin cannot be demoted.
- Emails are the same person whatever the upper or lower case.
- Errors shown to users must not tell whether an email has an account.
