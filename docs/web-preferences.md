# Web preferences

These instructions cover the source checkout on `main`. If your editor has no
**Screen profiles** section, [update the running service](deployment.md#update-an-existing-lan-editor)
and reload the page with JavaScript enabled.

Open **Preferences** or visit `/preferences`. Search for a section or a control.
Press Escape to clear the search. On a narrow screen, scroll the section links
sideways. With JavaScript enabled, screens at least 950 CSS pixels wide
show Save, Reset and Cancel below the section links in the sidebar. Narrower
screens put them after the last section. Resizing keeps unsaved values.
A reader can adjust their view. Sign in as an editor for picture
defaults, HTML template choices, after-add actions and shared settings.

Press **F1** to open the local Help panel without leaving the form. From
the search box, press **Down** or **Enter** to focus the first matching
category. Use arrows, **Home**, **End** or a category's first letter to
move between the visible sections. Press the same letter again for the next
match. **Enter** on a link moves focus to the section.

## Movie list and grouping

Under **Movies**, **Text limit per cell** accepts 0 through 999. The web
default is 200 characters. Enter 0 to show all text. The movie number,
title, original title and translated title remain visible in full. An
ellipsis marks shortened text. Inline editing opens the original value,
and saving these preferences leaves the catalog unchanged.

Editors can turn on **Color checkboxes by movie tag** to see a colored
outline around selection boxes in the table and posters. This works even
when **Color movies by their color tag** is off. Movies without a tag keep
the checkbox color set under **Keyboard shortcuts**.

Under **Groups → Group options**, choose **Remove all parentheses,
including Roman numerals** to group an actor such as “Lee (II)” with “Lee”.
Enable **Split lists after unclosed Roman numerals** for imported lists
such as “Lee (II), Chan (III, Taylor”. With both options, the groups are
“Lee”, “Chan (III” and “Taylor”. The same choices are available on the
catalog filter form. A custom field's own list settings still apply.

## Choose where to save a change

| What you want to change | Where to go | When it takes effect |
| --- | --- | --- |
| Light, dark or device theme | Theme or Workspace | Immediately, including other tabs on the same origin |
| Text size, high contrast, underlines or reduced motion | Accessibility | Immediately. Device contrast and motion preferences still apply |
| Layout, rows, columns, sort, groups, title format or language | Catalog page and the corresponding sections | **Save preferences**. Explicit display choices in links can override defaults |
| Phone and tablet layouts, larger controls | Screen profiles | Saved locally on change. Reopen the catalog home page to apply layout and rows |
| Previous/next keys, checkbox color and confirmations | Keyboard shortcuts | **Save preferences** |
| Job polling, alerts and diagnostic refresh | Refresh automatically | Saved locally on change. Reopen an existing progress page to pick up new defaults |
| Picture limits by source | [Picture defaults](web-picture-settings.md) | **Save preferences**. Later submissions on each upload or preview can update that source |
| Template, after-add action and picture drop behavior | HTML template preview, Add movie and Pictures dropped on a movie | **Save preferences** in this browser |
| Toolbar visibility, grid, pane split and named layouts | Catalog → Workspace | Stored in this browser, separately from the form |
| Script language, recent script and preview protections | [Script Manager](web-script-preferences.md) | Save for the current sign-in |
| [Search links](web-search-sites.md) and new record defaults | Shared settings | Save on the linked editor page. Search links are shared by catalogs in that directory. Record defaults belong to the catalog |

Save pending form changes before opening another page. **Cancel** leaves the form
without saving it. Choices that applied immediately stay in effect.

## Set up a phone and a desktop

1. Under **Catalog page**, choose Table and 100 rows. Set **Sort by** to Title
   and enable [natural sorting](web-natural-order.md) for numbered sequels.
2. Under **Screen profiles**, choose Posters and 25 rows for Phone. Leave
   Tablet on **Default** to inherit each catalog choice independently.
3. Enable **Larger touch controls** if you prefer larger buttons, menus and
   form fields. This also applies on wider screens in the same browser.
4. Save, then open the catalog at `/`. The profile uses the viewport width
   in CSS pixels. Phone covers up to 650, tablet covers 651 through 1049,
   and wider windows use the regular defaults.

Profiles apply on a fresh visit to the catalog root. A bookmark with filters,
a layout, a page number or a fragment keeps that view. Rotating a device
does not interrupt the open list. Reopen `/` to use the new width.
To copy your setup to a different device, use the transfer steps below.

## Transfer settings

1. On the source device, save your preferences. Return to **Preferences →
   Transfer settings → Download settings**. The browser creates
   `amc-display.json` from the current display controls.
2. On the destination, download its current settings first if you may want
   to go back. Choose **Restore from file** and open the trusted JSON file.
3. Review the current and proposed values. **Cancel** leaves the settings
   unchanged. **Restore settings** validates the choices, saves them and
   returns to Preferences. Look for **Settings restored.**
4. Check the home page and one movie. To undo the transfer, restore the
   destination file saved in step 2.

The file includes theme, accessibility, navigation, screen profiles, table
columns, sorting, grouping, title formatting, language and refresh defaults.
It also includes the order and visibility of built-in toolbar buttons, custom commands, keyboard assignments
and Quick Commands pins. Recent file links stay on the original device.
Named workspaces save these command choices locally. Select a workspace
before downloading to transfer its active assignments.
It may contain custom field names and text you typed into display formats.
Review it before sharing. The transfer excludes credentials, server folders,
search history, site links, notification permissions, automation, picture
processing, named workspaces and scripts. It contains no movie records or
artwork. Use a [collection backup](getting-started.md#back-up-and-restore)
to move the library.

Use the original JSON file, at most 64 KiB, from a compatible version and
catalog. Unknown controls, unsupported values or missing custom columns can
prevent restoration. If saving fails, check browser cookie and local storage
permissions and try a fresh export. Browser privacy settings, changing host
or port and private browsing can make saved local choices appear to vanish.

## Follow long jobs

Under **Refresh automatically**, turn on background job refresh and select
two, five or ten seconds. Keep the progress tab open. When a job has a result,
an error or a script question, the progress page opens the next step.

- **Off** is the default for notifications. Background tabs can pause polling.
- **In this tab** adds a banner and marks the title of a hidden tab. This
  works on an HTTP LAN. A browser can delay background timers.
- **System notifications** requires a supported secure origin and browser
  permission. Select **Enable system notifications** to request it. Use the
  browser's site settings to revoke permission. Alerts omit movie names.

An alert means there is an update to review. Applying a preview still requires
your decision. Closing the tab ends its alerts. Reopen the job from the catalog
in the same session if it is still available. The [Bugs log](web.md#bugs-and-diagnostics)
has its own ten-second refresh option and skips hidden tabs.

## Reset and recovery

**Reset accessibility settings** affects only the accessibility controls.
**Use the standard settings** restores the form, navigation, theme, display
profiles, touch controls, accessibility, polling and alert defaults. For
editors it also clears the picture-processing defaults. Named workspaces,
remembered task forms, shared search links and catalog records are separate.
Use **Reset catalog layout** in Workspace for toolbar and pane choices.

Form defaults use a preferences cookie for up to one year. Local choices use
browser storage for this site and can persist after sign-out. Use separate
browser profiles on a shared computer. See the [desktop comparison](web-preferences-audit.md)
for the original AMC categories and implementation evidence.
