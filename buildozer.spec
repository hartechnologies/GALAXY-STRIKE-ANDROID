[app]

title = GALAXY STRIKE
package.name = galaxystrike
package.domain = com.hartechnologies
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,mp3
version = 1.0.0
requirements = python3,pygame-ce
orientation = landscape
fullscreen = 1

# Community python-for-android pygame-ce recipe.
p4a.fork = AnGlonchas
p4a.branch = develop
p4a.bootstrap = sdl2

android.api = 35
android.minapi = 23
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True
android.permissions = VIBRATE

source.exclude_dirs = .git,.github,__pycache__,bin,.buildozer

[buildozer]
log_level = 2
warn_on_root = 1
