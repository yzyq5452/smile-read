# Workspace Rules — SmileRead (微笑伴读)

After any code, UI, data, or configuration modification in this repository (unless the user explicitly asks not to deploy yet):

1. **Bump Android APK version** in `android/app/build.gradle.kts`:
   - Increment `versionCode` by `+1`.
   - Bump `versionName` (e.g., patch/minor increment).
2. **Commit and push to `origin main`**:
   - Stage only the intended modified files, create a clear commit message, and run `git push origin main`.
   - Pushing to `main` automatically updates the hosted web site (GitHub Pages / EdgeOne Pages) and triggers `.github/workflows/build-android.yml` to build and publish `SmileRead-Android.apk` to GitHub Releases (`latest`).
3. **Verify the cloud APK build**:
   - Check the `Build Android APK` GitHub Actions workflow run for the pushed commit SHA and confirm it succeeds before wrapping up.
4. **Security**:
   - Never print, echo, or commit tokens or credentials from git remotes or environment variables.
