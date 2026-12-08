# PlantUML Preview for OpenIDEA

PlantUML Preview renders PlantUML diagrams inside [OpenIDEA](https://openidea.sh/). Write source text in a tool window, press Render, and read the SVG diagram beside it without leaving the IDE.

English is the primary documentation language; Simplified Chinese is available in the plugin interface and in [README.zh-CN.md](README.zh-CN.md).

## Features

- **Dedicated editor**: Edit PlantUML source in a right-side tool window.
- **Template gallery**: Insert a ready-made example for sequence, class, use case, activity, component, state, ER, Gantt, mind map, timing, JSON or deployment diagrams.
- **Share-link import**: Paste a PlantUML `~h` share link to load its source back into the editor. Decoding is local and needs no extra permission.
- **SVG rendering**: Render sequence, class, use case, activity, component, state and other PlantUML diagram types.
- **Preview zoom**: Zoom from 25% to 400% and reset with one click.
- **Quick syntax reference**: A collapsible cheat sheet for the most common PlantUML statements.
- **Optional auto-render**: Render automatically 800 ms after you stop typing (off by default).
- **Local persistence**: Keep the source text in OpenIDEA's local plugin storage across IDE restarts.
- **Copy actions**: Copy the PlantUML source, the rendered SVG markup, or the shareable PlantUML service URL.
- **Bilingual interface**: Switch between English and Chinese in one window.
- **Keyboard shortcut**: `Ctrl+Enter` (or `Cmd+Enter`) renders the current source.

## Installation

### From the marketplace

1. Open **Settings › Plugins › Marketplace**.
2. Search for **PlantUML Preview**.
3. Click **Install** and review the requested permissions.
4. Open **PlantUML Preview** in the right tool window, or run **Tools › PlantUML Preview: Open**.

### From a local package for testing

1. Build or obtain `handlos23.plantuml-preview-0.2.0.oiplugin`.
2. Open **Settings › Plugins**.
3. Open the gear menu and choose **Install Plugin from Package File…**.
4. Select the `.oiplugin` file and review the permissions.
5. Open the tool window as above.

### From a linked source folder

```bash
openidea-plugin link /path/to/openidea-plantuml-preview
```

After rebuilding, use **Reload from Disk** on the plugin's detail page in **Settings › Plugins**.

## Quick start

1. Open **Tools › PlantUML Preview: Open**.
2. Enter PlantUML source, for example:

   ```plantuml
   @startuml
   Alice -> Bob: Hello
   Bob --> Alice: Hi
   @enduml
   ```

3. Click **Render** (or press `Ctrl+Enter` / `Cmd+Enter`). The SVG diagram appears below the editor.
4. Pick a **Template** and click **Insert** if you do not want to write syntax from scratch.
5. Paste a PlantUML `~h` link into the import field and click **Import link** to reuse someone else's source.
6. Use the zoom buttons for a closer look, the syntax reference for reminders, and **Copy source** / **Copy SVG** / **Copy link** to share.
7. Click **Save** to keep the source locally. Enable **Auto-render** if you want the diagram to refresh while typing.

## Permissions and data use

PlantUML Preview requests exactly three capabilities:

| Capability | Why it is needed |
| --- | --- |
| `storage` | Saves the source text in local plugin storage so it survives IDE restarts. |
| `net:www.plantuml.com` | Sends the hex-encoded source over HTTPS to the public PlantUML rendering service and reads back the SVG. |
| `clipboard` | Copy SVG / Copy link write through the host clipboard API. The web view's permissions policy blocks `navigator.clipboard`, so the page delegates copying to the host. |

The plugin does **not** request project-file, editor, process-execution, database or VCS access. It does not read your project files or editor content, and it does not run local commands.

**Data disclosure:** the PlantUML source you choose to render is sent to `www.plantuml.com`, a third-party public rendering service. Do not render diagrams containing secrets, credentials or internal data you are not allowed to send to that service. The plugin logs operation names only; source text is never written to logs or echoed back in error messages.

## Development

Requires Rust with the `wasm32-wasip2` target and the OpenIDEA CLI.

```bash
cargo fmt --check
cargo check
cargo clippy --all-targets
cargo test
openidea-plugin check .
openidea-plugin build
```

See [docs/PUBLISHING.md](docs/PUBLISHING.md) for the signed release and community registry steps.

## License

MIT. See [LICENSE](LICENSE).
