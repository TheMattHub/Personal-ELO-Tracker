# Security Policy

This is a small hobby project, run at your own risk — but if you find a security
vulnerability, please report it responsibly.

## Reporting a vulnerability

**Do not open a public issue.** Instead, email matteo.brunetti1@gmail.com with:

- A description of the vulnerability and its potential impact
- Steps to reproduce it
- Any suggested fix, if you have one

I'll aim to acknowledge reports within a few days. This project has no paid support or
SLA, so please be patient — it's maintained in spare time.

## Scope

What the app does:

- Passwords are hashed with scrypt. Changing one signs out all other devices.
- Repeated wrong passwords and setup codes are slowed down. Reset links work once.
- Requests from other sites cannot change anything, and pages cannot be framed.
- Groups are only visible to their members. Emails are only visible to group admins.
- Only the site admin, which is the first account, can export, import or reset passwords.
- With `OPEN_REGISTRATION=0`, and always on Cloudflare, registering needs an invite link.

What it leaves to you:

- HTTPS, unless you host on Cloudflare. Do not put plain HTTP on the public internet.
- Backups away from the host. Exports and snapshot files contain emails and password
  hashes, so treat them like passwords.
- Trust in the site admin and group admins, who can edit any result in their groups.
