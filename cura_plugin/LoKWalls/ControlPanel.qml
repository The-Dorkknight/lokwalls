// Copyright (c) 2026 Matthew Armstrong (https://github.com/The-Dorkknight)
// Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
// Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
// Control panel window, PANEL_VERSION 2. Everything shown comes from ControlPanel.py; copy both unchanged.
import QtQuick 2.15
import QtQuick.Window 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

import UM 1.5 as UM
import Cura 1.1 as Cura

Window
{
    id: win
    title: panel.title
    flags: Qt.Dialog | Qt.CustomizeWindowHint | Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowCloseButtonHint
    modality: Qt.NonModal
    width: 600 * screenScaleFactor
    height: 790 * screenScaleFactor
    minimumWidth: 320 * screenScaleFactor
    minimumHeight: 260 * screenScaleFactor
    color: UM.Theme.getColor("main_background")

    readonly property int gap: UM.Theme.getSize("default_margin").width
    readonly property int small: UM.Theme.getSize("narrow_margin").width
    readonly property int fieldWidth: 84 * screenScaleFactor
    readonly property bool twoColumns: width >= 540 * screenScaleFactor
    readonly property var plan: JSON.parse(panel.layoutJson)
    readonly property var values: JSON.parse(panel.valuesJson)

    function usable(field) { return !field.when || values[field.when[0]] === field.when[1] }
    function press(name)
    {
        keys.forceActiveFocus()             // a number still being typed is kept first
        panel.act(name)
    }

    onXChanged: settle.restart()
    onYChanged: settle.restart()
    onWidthChanged: settle.restart()
    onHeightChanged: settle.restart()
    onClosing: { keys.forceActiveFocus(); panel.remember() }
    Timer { id: settle; interval: 400; onTriggered: panel.remember() }

    component Buttons: Flow
    {
        property var list: []
        spacing: win.small
        Repeater
        {
            model: list
            delegate: Loader
            {
                property var info: modelData
                sourceComponent: info.primary ? strong : plain
            }
        }
    }
    Component
    {
        id: strong
        Cura.PrimaryButton { objectName: "panel_" + parent.info.id; text: parent.info.text; onClicked: win.press(parent.info.id) }
    }
    Component
    {
        id: plain
        Cura.SecondaryButton { objectName: "panel_" + parent.info.id; text: parent.info.text; onClicked: win.press(parent.info.id) }
    }

    Component
    {
        id: numberField
        RowLayout
        {
            readonly property var f: parent.f
            enabled: win.usable(f)
            opacity: enabled ? 1 : 0.45
            spacing: win.small
            UM.Label
            {
                Layout.fillWidth: true
                text: f.label
                elide: Text.ElideRight
                HoverHandler { id: over }
                UM.ToolTip { text: f.tip || ""; visible: over.hovered && text !== ""; targetPoint: Qt.point(0, Math.round(parent.height / 2)) }
            }
            Cura.TextField
            {
                id: box
                objectName: "field_" + f.key
                Layout.preferredWidth: win.fieldWidth
                selectByMouse: true
                function sync() { text = win.values[f.key] }
                Component.onCompleted: sync()
                onEditingFinished: { panel.setValue(f.key, text); sync() }
                Connections { target: win; function onValuesChanged() { if (!box.activeFocus) box.sync() } }
            }
            UM.Label { Layout.preferredWidth: 26 * screenScaleFactor; text: f.unit || ""; color: UM.Theme.getColor("text_inactive") }
        }
    }
    Component
    {
        id: checkField
        UM.CheckBox
        {
            readonly property var f: parent.f
            objectName: "field_" + f.key
            enabled: win.usable(f)
            text: f.label
            checked: win.values[f.key] === "1"
            onClicked:
            {
                panel.setValue(f.key, checked ? "1" : "0")
                checked = Qt.binding(function() { return win.values[f.key] === "1" })
            }
        }
    }
    Component
    {
        id: choiceField
        Flow
        {
            readonly property var f: parent.f
            enabled: win.usable(f)
            spacing: win.gap
            UM.Label { text: f.label; height: radios.count > 0 && radios.itemAt(0) ? radios.itemAt(0).height : implicitHeight; verticalAlignment: Text.AlignVCenter }
            Repeater
            {
                id: radios
                model: f.options
                delegate: Cura.RadioButton
                {
                    objectName: "field_" + f.key + "_" + modelData[0]
                    text: modelData[1]
                    autoExclusive: false
                    checked: win.values[f.key] === modelData[0]
                    onClicked:
                    {
                        panel.setValue(f.key, modelData[0])
                        checked = Qt.binding(function() { return win.values[f.key] === modelData[0] })
                    }
                }
            }
        }
    }

    Item
    {
        id: keys
        anchors.fill: parent
        focus: true
        Keys.onEscapePressed: win.close()

        ScrollView
        {
            id: scroll
            anchors { left: parent.left; right: parent.right; top: parent.top; bottom: foot.top; margins: win.gap; rightMargin: 2 }
            clip: true
            contentWidth: availableWidth
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ScrollBar.vertical: UM.ScrollBar
            {
                id: bar
                parent: scroll
                anchors { top: parent.top; right: parent.right; bottom: parent.bottom }
            }

            Column
            {
                id: body
                width: scroll.availableWidth - 20 * screenScaleFactor
                spacing: win.gap

                Repeater
                {
                    model: win.plan.sections
                    delegate: Column
                    {
                        id: part
                        readonly property var section: modelData
                        width: body.width
                        spacing: win.small

                        Rectangle { visible: index > 0; width: parent.width; height: 1; color: UM.Theme.getColor("lining") }
                        UM.Label { text: part.section.title; font: UM.Theme.getFont("medium_bold") }
                        UM.Label
                        {
                            visible: text !== ""
                            width: parent.width
                            wrapMode: Text.WordWrap
                            text: part.section.note || ""
                            color: UM.Theme.getColor("text_medium")
                        }
                        GridLayout
                        {
                            width: parent.width
                            columns: win.twoColumns ? 2 : 1
                            columnSpacing: win.gap * 2
                            rowSpacing: win.small
                            Repeater
                            {
                                model: part.section.fields || []
                                delegate: Loader
                                {
                                    readonly property var f: modelData
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1        // equal columns
                                    Layout.columnSpan: f.type === "number" || f.type === "int" || !win.twoColumns ? 1 : 2
                                    sourceComponent: f.type === "check" ? checkField : f.type === "choice" ? choiceField : numberField
                                }
                            }
                        }
                        Buttons { width: parent.width; list: part.section.actions || [] }
                    }
                }
            }
        }

        Column
        {
            id: foot
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: win.gap }
            spacing: win.small
            Rectangle { width: parent.width; height: 1; color: UM.Theme.getColor("lining") }
            UM.Label { objectName: "panelHeadline"; visible: text !== ""; width: parent.width; elide: Text.ElideRight; text: panel.headline; textFormat: Text.PlainText }
            UM.Label { objectName: "panelStatus"; visible: text !== ""; width: parent.width; wrapMode: Text.WordWrap; maximumLineCount: 5; elide: Text.ElideRight; text: panel.status; textFormat: Text.PlainText }
            Buttons { width: parent.width; list: win.plan.footer.concat([{"id": "reset", "text": "Reset settings"}]) }
            UM.Label { width: parent.width; wrapMode: Text.WordWrap; text: panel.version; font: UM.Theme.getFont("small"); color: UM.Theme.getColor("text_medium") }
        }
    }
}
