#!/usr/bin/env python3
"""r64: inject console-unlock debug + fbcon/fbmem breadcrumbs into k510/apply.py."""
import os

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8").read()
if "K7DBG r64_inject" in s:
    print("r64_inject already applied")
    raise SystemExit(0)

anchor = '    print("OK: SM7250 5.10 patches applied to", root)\n'
block = r'''    # --- K7DBG r64_inject: keep console alive through register_framebuffer and trace fbcon
    FB = "drivers/video/fbdev/core/fbmem.c"
    k7add(FB,
        "static bool lockless_register_fb;\n",
        "static bool lockless_register_fb = true; /* K7DBG r64: debug console lock */\n")
    k7add(FB,
        "int\nregister_framebuffer(struct fb_info *fb_info)\n{\n\tint ret;\n\n\tmutex_lock(&registration_lock);\n\tret = do_register_framebuffer(fb_info);\n\tmutex_unlock(&registration_lock);\n\n\treturn ret;\n}\n",
        "int\nregister_framebuffer(struct fb_info *fb_info)\n{\n\tint ret;\n\n"
        "\tpr_info(\"K7DBG: regfb entry node=%d\\n\", fb_info->node);\n"
        "\tmutex_lock(&registration_lock);\n"
        "\tpr_info(\"K7DBG: regfb registration_lock held\\n\");\n"
        "\tret = do_register_framebuffer(fb_info);\n"
        "\tpr_info(\"K7DBG: regfb do_register done ret=%d\\n\", ret);\n"
        "\tmutex_unlock(&registration_lock);\n\n\treturn ret;\n}\n")
    k7add(FB,
        "static int do_register_framebuffer(struct fb_info *fb_info)\n{\n\tint i, ret;\n\tstruct fb_videomode mode;\n\n\tif (fb_check_foreignness(fb_info))\n",
        "static int do_register_framebuffer(struct fb_info *fb_info)\n{\n\tint i, ret;\n\tstruct fb_videomode mode;\n\n"
        "\tpr_info(\"K7DBG: do_regfb entry\\n\");\n"
        "\tif (fb_check_foreignness(fb_info))\n")
    k7add(FB,
        "\t} else\n\t\tfb_init_device(fb_info);\n",
        "\t} else\n\t\tfb_init_device(fb_info);\n"
        "\tpr_info(\"K7DBG: do_regfb device_add done dev=%px\\n\", fb_info->dev);\n")
    k7add(FB,
        "\tif (!lockless_register_fb)\n\t\tconsole_lock();\n\telse\n\t\tatomic_inc(&ignore_console_lock_warning);\n\tlock_fb_info(fb_info);\n\tret = fbcon_fb_registered(fb_info);\n\tunlock_fb_info(fb_info);\n",
        "\tpr_info(\"K7DBG: do_regfb fbcon call lockless=%d\\n\", lockless_register_fb);\n"
        "\tif (!lockless_register_fb)\n\t\tconsole_lock();\n\telse\n\t\tatomic_inc(&ignore_console_lock_warning);\n\tlock_fb_info(fb_info);\n"
        "\tret = fbcon_fb_registered(fb_info);\n"
        "\tpr_info(\"K7DBG: do_regfb fbcon done ret=%d\\n\", ret);\n"
        "\tunlock_fb_info(fb_info);\n")

    FC = "drivers/video/fbdev/core/fbcon.c"
    k7add(FC,
        "int fbcon_fb_registered(struct fb_info *info)\n{\n\tint ret = 0, i, idx;\n\n\tWARN_CONSOLE_UNLOCKED();\n\n\tidx = info->node;\n\tfbcon_select_primary(info);\n",
        "int fbcon_fb_registered(struct fb_info *info)\n{\n\tint ret = 0, i, idx;\n\n"
        "\tpr_info(\"K7DBG: fbcon_registered entry node=%d\\n\", info->node);\n"
        "\tWARN_CONSOLE_UNLOCKED();\n\n\tidx = info->node;\n\tfbcon_select_primary(info);\n"
        "\tpr_info(\"K7DBG: fbcon_registered deferred=%d info_idx=%d\\n\", deferred_takeover, info_idx);\n")
    k7add(FC,
        "\t\tif (info_idx != -1)\n\t\t\tret = do_fbcon_takeover(1);\n",
        "\t\tif (info_idx != -1)\n\t\t{\n\t\t\tpr_info(\"K7DBG: fbcon takeover start\\n\");\n\t\t\tret = do_fbcon_takeover(1);\n"
        "\t\t\tpr_info(\"K7DBG: fbcon takeover done ret=%d\\n\", ret);\n\t\t}\n")
    k7add(FC,
        "static void fbcon_init(struct vc_data *vc, int init)\n{\n\tstruct fb_info *info;\n",
        "static void fbcon_init(struct vc_data *vc, int init)\n{\n\tstruct fb_info *info;\n"
        "\tpr_info(\"K7DBG: fbcon_init vc=%d init=%d\\n\", vc->vc_num, init);\n")
    k7add(FC,
        "\t\t    !(ops->flags & FBCON_FLAGS_INIT)) {\n\t\t\tret = info->fbops->fb_set_par(info);\n\n\t\t\tif (ret)\n",
        "\t\t    !(ops->flags & FBCON_FLAGS_INIT)) {\n"
        "\t\t\tpr_info(\"K7DBG: fbcon_init calling fb_set_par\\n\");\n"
        "\t\t\tret = info->fbops->fb_set_par(info);\n"
        "\t\t\tpr_info(\"K7DBG: fbcon_init fb_set_par done ret=%d\\n\", ret);\n\n\t\t\tif (ret)\n")

    D = "drivers/gpu/drm/drm_fb_helper.c"
    k7add(D,
        "\t__drm_fb_helper_restore_fbdev_mode_unlocked(fb_helper, force);\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_set_par);\n",
        "\tpr_info(\"K7DBG: fb_set_par restore start force=%d\\n\", force);\n"
        "\t__drm_fb_helper_restore_fbdev_mode_unlocked(fb_helper, force);\n"
        "\tpr_info(\"K7DBG: fb_set_par restore done\\n\");\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_set_par);\n")

'''
assert anchor in s
s = s.replace(anchor, block + anchor, 1)
open(p, "w", encoding="utf-8").write(s)
print("r64_inject OK, new size", len(s))
