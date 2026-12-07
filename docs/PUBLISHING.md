# Publishing PlantUML Preview

This guide is for the maintainer. It covers a signed GitHub Release and the OpenIDEA community plugin registry. Do not perform these steps until the release has been tested in OpenIDEA.

## 1. Release checklist

1. Update the version in both `Cargo.toml` and `plugin.toml`.
2. Update `change-notes` in `plugin.toml` and, where needed, both README files and `locales/zh-CN.json`.
3. Run the quality gate:

   ```bash
   cargo fmt --check
   cargo check
   cargo clippy --all-targets
   cargo test
   python tests/browser_preview_smoke.py
   openidea-plugin check .
   openidea-plugin build
   ```

   `browser_preview_smoke.py` opens the real `src/page.html` in headless Chrome
   with a minimal host bridge and asserts that a 100x40 SVG actually decodes
   into the preview. The Rust `MockHost` tests cannot cover the HTML preview
   path, so both are required.

4. Test the staged plugin in OpenIDEA:
   - Open a trusted project.
   - Open **Tools › PlantUML Preview: Open** and confirm the sample renders.
   - Edit source, press Render, and verify the SVG updates.
   - Save source, reload the window, and confirm it is restored.
   - Test **Copy SVG** and **Copy link**.
   - Switch between English and Chinese.
   - Confirm an empty source shows an error and does not call the render service.
   - Confirm that a diagram with Chinese text renders correctly.
   - Review the permission prompt: only `storage` and `net:www.plantuml.com` should appear.

## 2. Sign the package

`handlos23` is already registered in `l0ng-ai/openidea-plugins` with a public key. Reuse the private key that corresponds to that key. If it is lost, do **not** silently create a replacement; follow the registry's key rotation/revocation process.

Keep the private key outside this repository. It is excluded by `.gitignore` (`*.key`, `*.pem`), but the safest location is outside the source tree entirely. Never upload it to GitHub and never attach it to a release.

```bash
openidea-plugin build
openidea-plugin pack . \
  --key /secure/path/to/handlos23.key \
  --publisher handlos23 \
  --out dist/handlos23.plantuml-preview-0.1.0.oiplugin

openidea-plugin check dist/handlos23.plantuml-preview-0.1.0.oiplugin
```

Verify that the ZIP inventory contains `SIGNATURE.json`:

```bash
unzip -l dist/handlos23.plantuml-preview-0.1.0.oiplugin
```

Calculate the SHA-256:

```bash
# Git Bash / macOS / Linux
sha256sum dist/handlos23.plantuml-preview-0.1.0.oiplugin

# Windows PowerShell
Get-FileHash dist/handlos23.plantuml-preview-0.1.0.oiplugin -Algorithm SHA256
```

The package filename must match the release asset exactly.

## 3. GitHub Release

The registry requires a public source repository and an open-source licence. For this project the expected repository is:

```text
https://github.com/handlos23/openidea-plantuml-preview
```

Create the repository and push the source (without `target/`, `dist/`, the `.openidea/` state directory, or private keys), then:

1. Tag the release `v0.1.0`.
2. Create a GitHub Release named `v0.1.0`.
3. Attach `handlos23.plantuml-preview-0.1.0.oiplugin`.
4. Include the user-facing change notes and the IDE version used for testing.

The resulting package URL will be:

```text
https://github.com/handlos23/openidea-plantuml-preview/releases/download/v0.1.0/handlos23.plantuml-preview-0.1.0.oiplugin
```

## 4. Add the community registry entry

In a fork of <https://github.com/l0ng-ai/openidea-plugins>, add `plugins/handlos23.plantuml-preview.toml`:

```toml
repository = "https://github.com/handlos23/openidea-plantuml-preview"

[[versions]]
version = "0.1.0"
package = "https://github.com/handlos23/openidea-plantuml-preview/releases/download/v0.1.0/handlos23.plantuml-preview-0.1.0.oiplugin"
sha256 = "<paste the package SHA-256 here>"
```

Do not add another `publishers/handlos23.toml` unless the publisher entry does not exist. Its existing public key must match the signing key.

Open a pull request. Registry CI will download the package, verify the SHA-256 and Ed25519 signature, run `openidea-plugin check`, and publish it into the community index after maintainer review.

For later versions, append a new `[[versions]]` table and keep older entries for IDEs with older API requirements. Note that replacing a release asset changes its SHA-256 and resets its download count in the index.

## 5. Notes for review

PlantUML Preview requests:

- `storage` to keep the source text locally.
- `net:www.plantuml.com` to render source through the declared HTTPS service.

It does not request network access to any other host, project-file access, editor access, clipboard, process execution, or IDE command execution. Its README explains that diagram source is sent to a third-party service and warns against rendering sensitive data.

The community registry is the correct target for this plugin. `plugins/official/` in the OpenIDEA repository is reserved for small API examples maintained by the core team, not for third-party products.
