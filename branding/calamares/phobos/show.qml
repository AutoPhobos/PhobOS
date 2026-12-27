/* PhobOS installer slides. Images are rendered by branding/src/render.py. */
import QtQuick 2.15
import calamares.slideshow 1.0

Presentation {
    id: presentation

    function onActivate() { timer.running = true }
    function onLeave() { timer.running = false }

    Timer {
        id: timer
        interval: 12000
        repeat: true
        onTriggered: presentation.goToNextSlide()
    }

    component Page: Slide {
        id: page
        property string picture
        property string heading
        property string copy
        property string small: ""

        // Slide leaves a margin by default; the picture should fill the area.
        anchors.fill: parent
        anchors.margins: 0

        Rectangle {
            anchors.fill: parent
            color: "#0B0807"
        }
        Image {
            anchors.fill: parent
            source: page.picture
            fillMode: Image.PreserveAspectCrop
            horizontalAlignment: Image.AlignRight
            smooth: true
        }
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: "#F20B0807" }
                GradientStop { position: 0.45; color: "#B30B0807" }
                GradientStop { position: 0.75; color: "#000B0807" }
            }
        }
        Column {
            anchors.left: parent.left
            anchors.leftMargin: 40
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width * 0.46
            spacing: 14

            Rectangle { width: 36; height: 3; radius: 1.5; color: "#DB6B35" }
            Text {
                width: parent.width
                text: page.heading
                color: "#F1E6DE"
                font.pixelSize: 28
                font.weight: Font.DemiBold
                wrapMode: Text.WordWrap
            }
            Text {
                width: parent.width
                text: page.copy
                color: "#F1E6DE"
                font.pixelSize: 15
                lineHeight: 1.35
                wrapMode: Text.WordWrap
            }
        }
        Text {
            anchors.left: parent.left
            anchors.leftMargin: 40
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 20
            width: parent.width * 0.55
            text: page.small
            color: "#B8A398"
            font.pixelSize: 11
            wrapMode: Text.WordWrap
        }
    }

    Page {
        picture: "slide1.jpg"
        heading: qsTr("Welcome to PhobOS™")
        copy: qsTr("A workspace for cybersecurity and AI security, based on Debian. The installer is copying the system now. This takes a few minutes.")
    }
    Page {
        picture: "slide2.jpg"
        heading: qsTr("Test AI systems, not just networks")
        copy: qsTr("Start a practice target on this computer with “phobos lab up”. Scan it with “phobos scan”. Only test systems you are authorized to test.")
    }
    Page {
        picture: "slide3.jpg"
        heading: qsTr("Quiet by default")
        copy: qsTr("The firewall is on, no service listens on the network, and nothing is reported home. Run “phobos doctor” after the first start to check your setup.")
        small: qsTr("PhobOS™ is a trademark of Simon Mayer. PhobOS is an independent project and is not endorsed by Debian.")
    }
}
