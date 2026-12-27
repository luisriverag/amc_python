# Script Manager preferences and desktop differences

In **Script Manager**, expand **Script preferences for this session**.
Choose a default site language and select **Save for this session**.
**Show scripts** switches languages for a single visit. Selecting
**All languages** shows even scripts with no declared language.

- **Open my most recent matching script without running it** opens the
  most recent matching script from this sign-in when you enter Script
  Manager. An explicit script or language selection takes priority.
  Filenames remembered from server startup do not count as your activity.
- **Protect non-empty fields from clearing** starts previews with the
  field protection box checked. Review the proposed changes before applying.
  Catalog field locks remain separate.
- **Pause at script messages (background)** starts manual previews with
  the pause box checked. Automatic after-add previews omit this pause.
  Stepping, breakpoints and watches still need to be chosen per preview.

Change either checkbox on the preview form to override it once.
**Reset script preferences** clears these four settings. They also expire
on sign-out, access revocation or server restart. The server keeps settings
for up to 128 sessions in memory. The preferences form never saves script
inputs, website permissions, file access or movie selections. A selection
is carried back to the manager after saving the form.

## Other desktop settings

| Desktop setting | Web editor behavior |
| --- | --- |
| Remember the script language | The desktop saves it across launches. The web editor saves it for one sign-in. |
| Select and preview the last script on opening | Opening the manager never starts a preview by itself. Automatic previews require a successful movie addition and an explicit choice under **Preferences → After adding a movie**. |
| Script options and public parameters | [Numeric options, configured previews and recent filenames](script-preferences.md) have separate lifetimes. Resetting manager preferences leaves those choices intact. |
| New movie values and numbering | **Default values** updates catalog defaults for movies and Extras. **Preferences** can select the first free number. You can enter a number directly when adding a movie. There is no separate desktop-style prompt before the form. |
| Application and script updates | **About → Check for updates** checks for application releases. Update checks from the script editor show a review before installation. The web editor cannot replace the running application or schedule unattended updates. |
| Proxy and website access | The operator controls the server proxy and allowed hosts. Editors cannot store proxy credentials or authorize websites for future previews. See [deployment settings](deployment.md#optional-https-access-for-website-scripts). |
