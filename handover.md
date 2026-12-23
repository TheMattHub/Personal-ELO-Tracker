# Moving the club to another host

This works in any direction: from a laptop to Cloudflare, or from one laptop to another.

1. **Old host:** sign in as the site admin, open **Data** and download the export.
   On versions without a site admin, any group owner or admin can do this.
2. **Old host:** stop the app, so nobody logs a match in the wrong place.
3. **New host:** [start the app](docs/hosting.md) and create the first account.
4. **New host:** open **Data** and import the file.
5. **New host:** open **Invite** and send the new link to everyone.

Players, passwords, groups, matches, ratings and tournaments all come along. Your account on
the new host stays, and keeps running the site. If the export has an account with the same
email, the two become one. A backup is made before the import, so you can undo it on the
**Data** page.

The export holds names, emails and password hashes. Send it privately and never commit it.
