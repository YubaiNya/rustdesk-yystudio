"""Change labels while retaining the existing service, package and IPC identities."""
def apply(root, replace, after, profile):
    f="flutter/windows/runner/Runner.rc"
    replace(f,'VALUE "FileDescription", "RustDesk Remote Desktop"','VALUE "FileDescription", "YLink Remote Desktop"')
    replace(f,'VALUE "ProductName", "RustDesk"','VALUE "ProductName", "YLink"')
    f="flutter/android/app/src/main/AndroidManifest.xml"
    replace(f,'android:label="RustDesk"','android:label="YLink"')
    replace(f,'android:label="RustDesk Input"','android:label="YLink Input"')
    replace('flutter/lib/desktop/widgets/tabbar_widget.dart','"RustDesk",','"YLink",')
    replace('flutter/lib/mobile/pages/home_page.dart','return Text(bind.mainGetAppNameSync());',"return const Text('YLink');")
    replace('flutter/lib/desktop/pages/desktop_home_page.dart','translate("Your Desktop"),',
            """'YLink · ${translate("Your Desktop")}',""")
    replace('flutter/lib/main.dart',': bind.mainGetAppNameSync(),',": 'YLink',")
