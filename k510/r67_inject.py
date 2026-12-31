#!/usr/bin/env python3
"""r67: breadcrumbs around drm_fb_helper hotplug_event / set_par return and fbdev open."""
import os

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8").read()
if "K7DBG r67_inject" in s:
    print("r67_inject already applied")
    raise SystemExit(0)

anchor = '    print("OK: SM7250 5.10 patches applied to", root)\n'
assert anchor in s, "final print anchor missing"
block = r'''    # --- K7DBG r67_inject: pinpoint post-fb_set_par hang and caller
    _R67D = "drivers/gpu/drm/drm_fb_helper.c"
    _r67p = os.path.join(root, _R67D)
    _r67s = open(_r67p, encoding="utf-8").read()

    def _r67rep(old, new):
        nonlocal _r67s
        if new in _r67s:
            return
        if old not in _r67s:
            print("K7DBG r67 MISS", repr(old[:70]))
            return
        _r67s = _r67s.replace(old, new, 1)
        print("K7DBG r67 patch ok", repr(new[:50]))

    _r67rep(
        "int drm_fb_helper_set_par(struct fb_info *info)\n{\n\tpr_info(\"K7DBG: fb_set_par entry\\n\");\n",
        "int drm_fb_helper_set_par(struct fb_info *info)\n{\n"
        "\tpr_info(\"K7DBG: r67 fb_set_par entry caller=%pS\\n\", __builtin_return_address(0));\n")
    _r67rep(
        "\tpr_info(\"K7DBG: fb_set_par restore done\\n\");\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_set_par);\n",
        "\tpr_info(\"K7DBG: fb_set_par restore done\\n\");\n"
        "\tpr_info(\"K7DBG: r67 fb_set_par before return\\n\");\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_set_par);\n")
    _r67rep(
        "\tdo_delayed = fb_helper->delayed_hotplug;\n\tif (do_delayed)\n\t\tfb_helper->delayed_hotplug = false;\n\tmutex_unlock(&fb_helper->lock);\n\n\tif (do_delayed)\n\t\tdrm_fb_helper_hotplug_event(fb_helper);\n\n\treturn ret;\n}\n",
        "\tdo_delayed = fb_helper->delayed_hotplug;\n"
        "\tpr_info(\"K7DBG: r67 restore after commit ret=%d delayed=%d\\n\", ret, do_delayed);\n"
        "\tif (do_delayed)\n\t\tfb_helper->delayed_hotplug = false;\n"
        "\tmutex_unlock(&fb_helper->lock);\n"
        "\tpr_info(\"K7DBG: r67 restore mutex unlocked\\n\");\n"
        "\tif (do_delayed) {\n\t\tpr_info(\"K7DBG: r67 restore call delayed hotplug\\n\");\n"
        "\t\tdrm_fb_helper_hotplug_event(fb_helper);\n"
        "\t\tpr_info(\"K7DBG: r67 restore delayed hotplug done\\n\");\n\t}\n"
        "\tpr_info(\"K7DBG: r67 restore returning ret=%d\\n\", ret);\n\n\treturn ret;\n}\n")
    _r67rep(
        "int drm_fb_helper_hotplug_event(struct drm_fb_helper *fb_helper)\n{\n",
        "int drm_fb_helper_hotplug_event(struct drm_fb_helper *fb_helper)\n{\n"
        "\tpr_info(\"K7DBG: r67 hotplug_event entry caller=%pS\\n\", __builtin_return_address(0));\n")
    _r67rep(
        "\tdrm_client_modeset_probe(&fb_helper->client, fb_helper->fb->width, fb_helper->fb->height);\n\tdrm_setup_crtcs_fb(fb_helper);\n\tmutex_unlock(&fb_helper->lock);\n\n\tdrm_fb_helper_set_par(fb_helper->fbdev);\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_hotplug_event);\n",
        "\tpr_info(\"K7DBG: r67 hotplug_event before modeset_probe\\n\");\n"
        "\tdrm_client_modeset_probe(&fb_helper->client, fb_helper->fb->width, fb_helper->fb->height);\n"
        "\tdrm_setup_crtcs_fb(fb_helper);\n\tmutex_unlock(&fb_helper->lock);\n"
        "\tpr_info(\"K7DBG: r67 hotplug_event before set_par\\n\");\n"
        "\tdrm_fb_helper_set_par(fb_helper->fbdev);\n"
        "\tpr_info(\"K7DBG: r67 hotplug_event set_par returned\\n\");\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_hotplug_event);\n")
    _r67rep(
        "static int drm_fbdev_fb_open(struct fb_info *info, int user)\n{\n\tstruct drm_fb_helper *fb_helper = info->par;\n",
        "static int drm_fbdev_fb_open(struct fb_info *info, int user)\n{\n\tstruct drm_fb_helper *fb_helper = info->par;\n"
        "\tpr_info(\"K7DBG: r67 fbdev_fb_open user=%d caller=%pS\\n\", user, __builtin_return_address(0));\n")
    open(_r67p, "w", encoding="utf-8").write(_r67s)
    print("K7DBG r67_inject done fb_helper len", len(_r67s))

'''
s = s.replace(anchor, block + anchor, 1)
open(p, "w", encoding="utf-8").write(s)
print("r67_inject OK, new size", len(s))
