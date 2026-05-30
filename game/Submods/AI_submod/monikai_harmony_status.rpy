# game/Submods/AI_submod/monikai_harmony_status.rpy
# Harmony Link Connection Status Indicator
# This file is additive -- it does not modify any existing submod code.

init python:
    # Harmony Link connection state (updated by bridge STATUS commands)
    harmony_link_connected = not renpy.python.store.monikai_no_server if "monikai_no_server" in dir() else True

    def harmony_status_button():
        if "harmony_link_status" not in config.overlay_screens:
            config.overlay_screens.append("harmony_link_status")

screen harmony_link_status():
    zorder 15
    style_prefix "hkb"

    vbox:
        xpos 0.05
        yanchor 1.0
        ypos 200

        if renpy.get_screen("hkb_overlay"):
            if harmony_link_connected:
                textbutton "● Connected" text_size 14 text_color "#88ff88"
            else:
                textbutton "○ Disconnected" text_size 14 text_color "#ff8888"
