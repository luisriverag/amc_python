# Script preferences in the web editor

In the Compose editor, [bundled scripts](deployment.md#bundled-scripts-in-the-editor)
can be temporary until you choose **Keep these scripts**. A [browser settings
transfer](web-preferences.md#transfer-settings) excludes script files, inputs
and permissions. For images returned by a script, choose **Preferences →
Picture defaults → Scripts** or review the [picture limits](web-picture-settings.md)
before applying a preview.

The [Script Manager](web.md#browser-script-manager) can remember numeric choices for the current
sign-in. Web editors can share a login secret, so a new session cannot reliably
identify the person who made an earlier choice.

| Setting | Who sees it and how long it lasts |
| --- | --- |
| Recent scripts | Each session shows its eight most recently previewed scripts first, followed by installed names from server startup. The next restart makes up to 20 recent filenames available to all editors. |
| Numeric options | Select **Remember numeric options for this session** before previewing. Choices apply only to that script and session. **Restore default values** clears the remembered choices. Signing out, revoking access or restarting ends access to them. |
| Parameters, including search terms and credentials | Ordinary previews do not remember parameter inputs. **Configure automatic preview** explicitly keeps public parameters and options for one named script in the current session. Never enter secrets here. Scripts with sensitive parameters require manual entry. |
| Live website access | The operator allows exact hostnames. Each manual, single-movie preview requires a new selection. Automatic previews stay offline. |
| Manager defaults | [Script preferences for this session](web-script-preferences.md) remembers a site language, recent-script selection, field protection and pausing at messages. Stepping only applies to the current preview. |
| Script defaults | Changes made through **Script properties** or **Edit script** update the shared script file for everyone. |

The server writes only filenames to `web-recent-scripts.json` beside the catalog.
Catalogs in the same folder share this file. Keep private information out of
filenames and shared scripts. To clear the history, stop the server, remove that
file and restart. Signing out leaves this shared history intact.

Use scripts you trust. A script can include inputs in its messages, proposed
movie changes or exported files. Review the preview before applying changes.
