"""Package the native Apple silicon app in isolation from iOS and simulator builds."""
import hashlib
import os
import platform
import plistlib
import tempfile
from pathlib import Path

from build_apple_core import ROOT, apple_identity, prepare_package, run, verify_resources


def package_mac(stage):
    package, _, _, _, resources = prepare_package(stage, {'macosx': ('aarch64-apple-darwin',)})
    derived = stage / 'derived'
    run('xcodebuild', '-project', package / 'Park.xcodeproj', '-scheme', 'HentaiPark',
        '-destination', 'generic/platform=macOS', '-configuration', 'Release',
        '-derivedDataPath', derived, 'ARCHS=arm64', 'ONLY_ACTIVE_ARCH=NO',
        'CODE_SIGN_IDENTITY=-', 'CODE_SIGN_STYLE=Manual', 'DEVELOPMENT_TEAM=',
        'build', cwd=package)
    app = derived / 'Build/Products/Release/HentaiPark.app'
    contents = app / 'Contents'
    identity = dict(line.split(' = ', 1) for line in apple_identity().splitlines())
    version, number = identity['MARKETING_VERSION'], identity['CURRENT_PROJECT_VERSION']
    metadata = plistlib.loads((contents / 'Info.plist').read_bytes())
    expected = {'DTPlatformName': 'macosx', 'CFBundleExecutable': 'HentaiPark',
                'CFBundleIdentifier': 'com.hentaipark.hentaiPark',
                'CFBundleShortVersionString': version, 'CFBundleVersion': number}
    for key, value in expected.items():
        if metadata.get(key) != value:
            raise ValueError(f'Unexpected {key} in built application')
    run('xcrun', 'lipo', contents / 'MacOS/HentaiPark', '-verify_arch', 'arm64')
    run('codesign', '--verify', '--deep', '--strict', app)
    verify_resources(resources, contents / 'Resources/ParkSources')

    archive = stage / f'HentaiPark-{version}-{number}-macOS-arm64.zip'
    run('ditto', '-c', '-k', '--keepParent', app, archive)
    unpacked = stage / 'check'
    run('ditto', '-x', '-k', archive, unpacked)
    run('codesign', '--verify', '--deep', '--strict', unpacked / app.name)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = archive.with_suffix('.zip.sha256')
    checksum.write_text(f'{digest}  {archive.name}\n', encoding='ascii')
    output = ROOT / 'test/distribution'
    output.mkdir(parents=True, exist_ok=True)
    for item in (archive, checksum):
        os.replace(item, output / item.name)
    print(f'Built {output / archive.name}')


if __name__ == '__main__':
    if platform.system() != 'Darwin':
        raise SystemExit('This build needs macOS with Xcode.')
    (ROOT / 'build').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temp:
        package_mac(Path(temp))
