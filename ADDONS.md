# Add-ons

An add-on is a separate app that joins Research Desk: it gets a page in the sidebar (shown in a frame), a card on Home
if it has one, and the desk starts it, keeps it running and runs its scheduled jobs. Research Travel is the first.
Install, update, turn off and remove them in **Settings → Add-ons**.

## Where things go

| What | Where |
|---|---|
| The add-on's program | `~/.research-desk/addons/<id>/` (replaced on update, deleted on removal) |
| Its data | the **Add-ons** folder of Settings → Your files, `<folder>/<id>/` (never touched by update or removal) |
| Its log | `~/.research-desk/addons/<id>.log` |
| On/off, last job runs | `~/.research-desk/addons.json` |

## addon.json

```json
{
  "id": "travel",                       // lower-case letters, digits, dashes
  "name": "Research Travel",
  "version": "0.2.0",
  "desk_min": "0.60.0",                 // the oldest desk it works with
  "description": "One line for Settings.",
  "entry": "app.py",                    // a Python file; the desk runs it with its own Python
  "args": ["serve"],
  "port": 8775,                         // where its server listens (127.0.0.1)
  "env": {"port": "RESEARCH_TRAVEL_PORT", "data": "RESEARCH_TRAVEL_HOME"},  // the variables it reads its port and data folder from
  "health": "/api/upcoming",            // answers when the server is up
  "card": "/api/desk-card",             // optional: Home card, see below
  "nav": {"path": "/travel", "label": "Travel", "title": "…", "icon": "<path d=…/>"},  // icon: SVG shapes on a 24×24 grid
  "jobs": [{"name": "Conference watch", "args": ["watch", "--quiet"], "weekday": 0, "hour": 9}],  // weekday 0 = Monday; leave out for daily
  "exclude": ["mac", "install.sh"]      // left out of the package
}
```

The desk also sets `RESEARCH_DESK_URL` for the add-on. The **Home card** endpoint returns
`{"title", "count", "items": [{"title", "meta", "href"}], "empty", "notes_title", "notes": ["…"]}`; `href` is added to
the add-on's page path.

If something already answers on the add-on's port (for example, the add-on installed on its own), the desk uses it
and does not start another copy.

## Releasing an add-on

```bash
python3 tools/package_addon.py "../Research Travel" --out dist --url-base https://example.org/downloads
```

This writes `dist/travel-0.2.0.zip` and its `.sha256`, and prints an entry for an **add-on list**: a JSON file
`{"addons": [entry, …]}` served over https. Point Settings → Add-ons → Add-on list at it, and the desk offers
installs and updates from it, checking each download against its SHA-256. A `.zip` can also be installed directly.
