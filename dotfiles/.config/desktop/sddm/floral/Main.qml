// Floral login screen for SDDM. Plain QtQuick only, so it runs on the Qt 5 and Qt 6
// greeters without extra modules. Colors, font, corners and the wallpaper come from
// theme.conf.user, which Floral rewrites whenever the desktop theme changes.
import QtQuick 2.15

Rectangle {
    id: root
    width: 1920
    height: 1080
    color: config.bg || "#0d0f12"

    property color fg: config.fg || "#ede6e3"
    property color muted: config.muted || "#929ba3"
    property color surface: config.surface || "#161a1e"
    property color overlay: config.overlay || "#252b31"
    property color accent: config.accent1 || "#d98279"
    property color accent2: config.accent2 || "#e89288"
    property color errorColor: config.error || "#cf5c5c"
    property color warnColor: config.warn || "#e2a569"
    property string font: config.font || "Noto Sans"
    property int radius: parseInt(config.radius) || 12
    property int userIndex: userModel.lastIndex >= 0 ? userModel.lastIndex : 0
    property int sessionIndex: sessionModel.lastIndex >= 0 ? sessionModel.lastIndex : 0
    property string message: ""
    property bool busy: false

    function userAt(i, role) {
        var value = userModel.data(userModel.index(i, 0), role)
        return value === undefined || value === null ? "" : String(value)
    }
    // Roles: Qt.UserRole + 1 name, + 2 realName, + 4 icon (SDDM's UserModel).
    property string userName: userAt(userIndex, Qt.UserRole + 1)
    property string realName: userAt(userIndex, Qt.UserRole + 2)
    property string userIcon: userAt(userIndex, Qt.UserRole + 4)
    property string sessionName: String(sessionModel.data(sessionModel.index(sessionIndex, 0), Qt.UserRole + 4) || "Default session")

    function login() {
        if (busy || password.text.length === 0)
            return
        busy = true
        message = ""
        sddm.login(userName, password.text, sessionIndex)
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            root.busy = false
            root.message = "Wrong password. Try again."
            password.text = ""
            password.forceActiveFocus()
            shake.restart()
        }
        function onLoginSucceeded() {
            root.message = ""
            fadeOut.start()
        }
    }

    // Wallpaper, dimmed so text stays readable on any picture.
    Image {
        id: wallpaper
        anchors.fill: parent
        source: config.background || ""
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        smooth: true
        opacity: 0
        Behavior on opacity { NumberAnimation { duration: 600; easing.type: Easing.OutCubic } }
        onStatusChanged: if (status === Image.Ready) opacity = 1
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.rgba(0, 0, 0, 0.35) }
            GradientStop { position: 0.55; color: Qt.rgba(0, 0, 0, 0.55) }
            GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.75) }
        }
    }

    Item {
        id: content
        anchors.fill: parent
        opacity: 0
        Component.onCompleted: { opacity = 1; password.forceActiveFocus() }
        Behavior on opacity { NumberAnimation { duration: 450; easing.type: Easing.OutCubic } }
        NumberAnimation { id: fadeOut; target: content; property: "opacity"; to: 0; duration: 300 }

        // Clock and date, high in the middle (same layout as the lock screen).
        Column {
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.16
            spacing: 4
            Text {
                id: clock
                anchors.horizontalCenter: parent.horizontalCenter
                color: root.fg
                font.family: root.font
                font.pixelSize: Math.round(root.height * 0.11)
                font.weight: Font.Light
                text: Qt.formatTime(new Date(), "HH:mm")
            }
            Text {
                id: date
                anchors.horizontalCenter: parent.horizontalCenter
                color: root.accent
                font.family: root.font
                font.pixelSize: 24
                font.weight: Font.DemiBold
                text: Qt.formatDate(new Date(), "dddd, MMMM d")
            }
            Timer {
                interval: 1000; running: true; repeat: true
                onTriggered: {
                    clock.text = Qt.formatTime(new Date(), "HH:mm")
                    date.text = Qt.formatDate(new Date(), "dddd, MMMM d")
                }
            }
        }

        // Who is logging in: picture (or initial), name, password.
        Column {
            id: card
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.5
            spacing: 14

            Item {
                anchors.horizontalCenter: parent.horizontalCenter
                width: 96; height: 96
                Rectangle {
                    anchors.fill: parent
                    radius: width / 2
                    color: root.overlay
                    border.color: root.accent
                    border.width: 2
                    Text {
                        anchors.centerIn: parent
                        visible: avatar.status !== Image.Ready
                        text: (root.realName || root.userName).charAt(0).toUpperCase()
                        color: root.accent
                        font.family: root.font
                        font.pixelSize: 40
                        font.weight: Font.DemiBold
                    }
                }
                Image {
                    id: avatar
                    source: root.userIcon.charAt(0) === "/" ? "file://" + root.userIcon : root.userIcon
                    visible: false
                    onStatusChanged: picture.requestPaint()
                }
                // Round picture without extra modules: a Canvas clipped to a circle.
                Canvas {
                    id: picture
                    anchors.fill: parent
                    anchors.margins: 3
                    visible: avatar.status === Image.Ready
                    onPaint: {
                        var ctx = getContext("2d")
                        ctx.reset()
                        if (avatar.status !== Image.Ready)
                            return
                        ctx.beginPath()
                        ctx.arc(width / 2, height / 2, width / 2, 0, 2 * Math.PI)
                        ctx.clip()
                        var scale = Math.max(width / avatar.implicitWidth, height / avatar.implicitHeight)
                        var w = avatar.implicitWidth * scale, h = avatar.implicitHeight * scale
                        ctx.drawImage(avatar, (width - w) / 2, (height - h) / 2, w, h)
                    }
                }
            }

            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 12
                Text {
                    visible: userModel.count > 1
                    text: "‹"
                    color: root.muted
                    font.pixelSize: 26
                    MouseArea { anchors.fill: parent; anchors.margins: -8; cursorShape: Qt.PointingHandCursor
                        onClicked: root.userIndex = (root.userIndex + userModel.count - 1) % userModel.count }
                }
                Text {
                    text: root.realName || root.userName
                    color: root.fg
                    font.family: root.font
                    font.pixelSize: 22
                    font.weight: Font.DemiBold
                }
                Text {
                    visible: userModel.count > 1
                    text: "›"
                    color: root.muted
                    font.pixelSize: 26
                    MouseArea { anchors.fill: parent; anchors.margins: -8; cursorShape: Qt.PointingHandCursor
                        onClicked: root.userIndex = (root.userIndex + 1) % userModel.count }
                }
            }

            Rectangle {
                id: field
                anchors.horizontalCenter: parent.horizontalCenter
                width: 320; height: 48
                radius: height / 2
                color: Qt.rgba(root.surface.r, root.surface.g, root.surface.b, 0.75)
                border.width: 2
                border.color: root.message ? root.errorColor : (keyboard.capsLock ? root.warnColor
                              : (password.activeFocus ? root.accent : Qt.rgba(root.muted.r, root.muted.g, root.muted.b, 0.4)))
                Behavior on border.color { ColorAnimation { duration: 150 } }
                transform: Translate { id: nudge; x: 0 }

                TextInput {
                    id: password
                    anchors.fill: parent
                    anchors.leftMargin: 22
                    anchors.rightMargin: 52
                    verticalAlignment: TextInput.AlignVCenter
                    horizontalAlignment: TextInput.AlignHCenter
                    echoMode: TextInput.Password
                    passwordCharacter: "●"
                    color: root.fg
                    font.family: root.font
                    font.pixelSize: 16
                    font.letterSpacing: 3
                    clip: true
                    focus: true
                    selectByMouse: false
                    onAccepted: root.login()
                    onTextChanged: if (text.length) root.message = ""
                    Keys.onEscapePressed: text = ""
                    Keys.onUpPressed: root.userIndex = (root.userIndex + userModel.count - 1) % userModel.count
                    Keys.onDownPressed: root.userIndex = (root.userIndex + 1) % userModel.count
                }
                Text {
                    anchors.centerIn: password
                    visible: password.text.length === 0
                    text: root.busy ? "Signing in…" : "Password"
                    color: root.muted
                    font.family: root.font
                    font.pixelSize: 15
                }
                Rectangle {
                    id: go
                    width: 36; height: 36; radius: 18
                    anchors.right: parent.right
                    anchors.rightMargin: 6
                    anchors.verticalCenter: parent.verticalCenter
                    color: goArea.containsMouse ? root.accent2 : root.accent
                    opacity: password.text.length ? 1 : 0.45
                    Behavior on opacity { NumberAnimation { duration: 150 } }
                    Text { anchors.centerIn: parent; text: "→"; color: root.color; font.pixelSize: 18; font.weight: Font.Bold }
                    MouseArea { id: goArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.login() }
                }
            }

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: root.message ? root.message : (keyboard.capsLock ? "Caps Lock is on" : "Enter to sign in")
                color: root.message ? root.errorColor : (keyboard.capsLock ? root.warnColor : root.muted)
                font.family: root.font
                font.pixelSize: 14
            }
        }

        SequentialAnimation {
            id: shake
            NumberAnimation { target: nudge; property: "x"; to: -12; duration: 50 }
            NumberAnimation { target: nudge; property: "x"; to: 10; duration: 70 }
            NumberAnimation { target: nudge; property: "x"; to: -6; duration: 60 }
            NumberAnimation { target: nudge; property: "x"; to: 0; duration: 60 }
        }

        // Session (click to change) on the left, power on the right.
        Row {
            anchors.left: parent.left
            anchors.bottom: parent.bottom
            anchors.margins: 32
            Pill {
                label: root.sessionName
                onClicked: root.sessionIndex = (root.sessionIndex + 1) % sessionModel.count
            }
        }
        Row {
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: 32
            spacing: 10
            Pill { label: "Sleep"; visible: sddm.canSuspend; onClicked: sddm.suspend() }
            Pill { label: "Restart"; visible: sddm.canReboot; onClicked: sddm.reboot() }
            Pill { label: "Shut down"; visible: sddm.canPowerOff; onClicked: sddm.powerOff() }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 40
            text: sddm.hostName
            color: root.muted
            font.family: root.font
            font.pixelSize: 13
        }
    }

    component Pill: Rectangle {
        id: pill
        property string label
        signal clicked
        height: 36
        width: text.implicitWidth + 32
        radius: height / 2
        color: area.containsMouse ? Qt.rgba(root.overlay.r, root.overlay.g, root.overlay.b, 0.9)
                                  : Qt.rgba(root.surface.r, root.surface.g, root.surface.b, 0.7)
        border.width: 1
        border.color: Qt.rgba(root.muted.r, root.muted.g, root.muted.b, 0.2)
        Behavior on color { ColorAnimation { duration: 150 } }
        Text {
            id: text
            anchors.centerIn: parent
            text: pill.label
            color: root.fg
            font.family: root.font
            font.pixelSize: 14
        }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: pill.clicked() }
    }
}
