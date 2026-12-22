# GALAXY STRIKE — Android build

This repository packages the existing Pygame game as an Android landscape APK using Buildozer/python-for-android with the community pygame-ce recipe branch.

## Touch controls
- Drag anywhere on the LEFT 62% of the screen to steer.
- Hold on the RIGHT 38% of the screen to fire.
- Keyboard controls remain available when running on desktop.

## Build APK with GitHub Actions
1. Push these files to the `main` branch of a GitHub repository.
2. Open **Actions** in GitHub.
3. Select **Build GALAXY STRIKE Android APK**.
4. Press **Run workflow** (or wait for a push-triggered build).
5. Open the completed workflow run and download the `galaxy-strike-android-apk` artifact.
6. Extract the ZIP and install the APK on your Android phone.

## Local desktop test
Install Python and Pygame, then run:
`python main.py`

## Notes
- The uploaded Python source is retained as the game base, including its embedded music and boss progression.
- The APK is configured for landscape mode and arm64 Android devices.
- GitHub's web uploader has a 25 MB per-file limit. Since the embedded-song `main.py` may exceed that, use Git from your PC to push it:
  `git add . && git commit -m "Add Galaxy Strike Android build" && git push`
\n\n## Android packaging compatibility\nThe upstream python-for-android project does not provide a standard, fully merged Pygame recipe in every release. This project pins the community pygame-ce recipe fork (`AnGlonchas` / `develop`). The GitHub Actions build is therefore a real build attempt, not a claim that the APK has already been produced or device-tested.\n