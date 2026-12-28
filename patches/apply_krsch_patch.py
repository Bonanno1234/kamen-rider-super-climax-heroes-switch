import sys, os, shutil, re

def patch_file(path, needle, replacement, check_already):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    if check_already in text:
        print(f"[SKIP] Already patched: {path}")
        return
    if needle not in text:
        raise RuntimeError(f"Needle not found in {path}:\n{needle}")
    text = text.replace(needle, replacement, 1)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"[OK] Patched: {path}")

def main():
    repo = sys.argv[1]
    script_dir = os.path.dirname(os.path.abspath(__file__))

    # 1. Copy KamenRider2P.h into Core/HLE/
    dst_h = os.path.join(repo, "Core", "HLE", "KamenRider2P.h")
    src_h = os.path.join(script_dir, "..", "src", "KamenRider2P.h")
    if not os.path.exists(src_h):
        src_h = os.path.join(script_dir, "KamenRider2P.h")
    shutil.copyfile(src_h, dst_h)
    print(f"[OK] Installed {dst_h}")

    # 2. Patch Core/HLE/sceCtrl.cpp
    sce_ctrl = os.path.join(repo, "Core", "HLE", "sceCtrl.cpp")
    patch_file(
        sce_ctrl,
        '#include "Core/HLE/sceCtrl.h"\n',
        '#include "Core/HLE/sceCtrl.h"\n#include "Core/HLE/KamenRider2P.h"\n',
        '#include "Core/HLE/KamenRider2P.h"'
    )
    with open(sce_ctrl, "r", encoding="utf-8") as f:
        sc_text = f.read()
    if "KamenRider2P::HandleCtrlRead" not in sc_text:
        m = re.search(r'(static\s+int\s+__CtrlReadBuffer\s*\(\s*u32\s+(\w+)\s*,\s*u32\s+(\w+)\s*,\s*bool\s+(\w+)\s*,\s*bool\s+(\w+)\s*\)\s*\{)', sc_text)
        if not m:
            raise RuntimeError("Could not find __CtrlReadBuffer signature in Core/HLE/sceCtrl.cpp")
        a_ptr, a_n, a_neg, a_peek = m.group(2), m.group(3), m.group(4), m.group(5)
        inject = (
            f"{m.group(1)}\n"
            f"\tif (KamenRider2P::HandleCtrlRead({a_ptr}, {a_n}, {a_neg}, {a_peek})) {{\n"
            f"\t\treturn (int){a_n};\n"
            f"\t}}\n"
        )
        sc_text = sc_text[:m.start()] + inject + sc_text[m.end():]
        with open(sce_ctrl, "w", encoding="utf-8", newline="\n") as f:
            f.write(sc_text)
        print(f"[OK] Patched __CtrlReadBuffer in {sce_ctrl}")
    else:
        print(f"[SKIP] Already patched __CtrlReadBuffer: {sce_ctrl}")

    # 3. Patch SDL/SDLJoystick.cpp
    sdl_joy = os.path.join(repo, "SDL", "SDLJoystick.cpp")
    patch_file(
        sdl_joy,
        '#include "SDL/SDLJoystick.h"\n',
        '#include "SDL/SDLJoystick.h"\n#include "Core/System.h"\n#include "Core/ELF/ParamSFO.h"\n',
        '#include "Core/ELF/ParamSFO.h"'
    )
    patch_file(
        sdl_joy,
        'void SDLJoystick::ProcessInput(const SDL_Event &event){\n\tswitch (event.type) {\n',
        'void SDLJoystick::ProcessInput(const SDL_Event &event){\n#if PPSSPP_PLATFORM(SWITCH)\n\t// KRSCH_SWITCH_PATCH: L3+R3 pause menu + block controller 2+ from driving P1\n\tif (event.type == SDL_CONTROLLERBUTTONDOWN && (event.cbutton.button == SDL_CONTROLLER_BUTTON_LEFTSTICK || event.cbutton.button == SDL_CONTROLLER_BUTTON_RIGHTSTICK)) {\n\t\tSDL_GameController *gc = SDL_GameControllerFromInstanceID(event.cbutton.which);\n\t\tif (gc && SDL_GameControllerGetButton(gc, SDL_CONTROLLER_BUTTON_LEFTSTICK) && SDL_GameControllerGetButton(gc, SDL_CONTROLLER_BUTTON_RIGHTSTICK)) {\n\t\t\tSystem_PostUIMessage(UIMessage::REQUEST_GAME_PAUSE);\n\t\t\treturn;\n\t\t}\n\t}\n\tif ((event.type == SDL_CONTROLLERBUTTONDOWN || event.type == SDL_CONTROLLERBUTTONUP) && getDeviceIndex(event.cbutton.which) >= 1) return;\n\tif (event.type == SDL_CONTROLLERAXISMOTION && getDeviceIndex(event.caxis.which) >= 1) return;\n#endif\n\tswitch (event.type) {\n',
        'KRSCH_SWITCH_PATCH'
    )

    # 4. Patch SDL/SDLMain.cpp (romfsInit + auto-boot + Horizontal Joy-Con + Standalone NSP env wrappers)
    sdl_main = os.path.join(repo, "SDL", "SDLMain.cpp")
    patch_file(
        sdl_main,
        '#define LIBNX_SWKBD_LIMIT 500 // enforced by HOS\n',
        '#include <switch.h>\n#include <sys/stat.h>\n#define LIBNX_SWKBD_LIMIT 500 // enforced by HOS\n\n'
        '#if PPSSPP_PLATFORM(SWITCH)\n'
        '// KRSCH_NSP_ENV_WRAP: Report krsch.json SVCs (e.g. CodeMemory 0x4B/0x4C for libnx JIT) in standalone NSP (NSO)\n'
        'extern "C" {\n'
        'size_t __nx_heap_size = 0x80000000; // 2 GiB heap on standalone NSP (leaves ~1.2 GiB for svcCreateSharedMemory; ignored on NRO)\n'
        'Handle __real_envGetOwnProcessHandle(void);\n'
        'bool __real_envIsSyscallHinted(unsigned svc);\n\n'
        'Handle __wrap_envGetOwnProcessHandle(void) {\n'
        '\treturn __real_envGetOwnProcessHandle();\n'
        '}\n\n'
        'bool __wrap_envIsSyscallHinted(unsigned svc) {\n'
        '\tif (__real_envIsSyscallHinted(svc)) return true;\n'
        '\tif (!envIsNso()) return false;\n'
        '\tswitch (svc) {\n'
        '\tcase 0x40: case 0x41: case 0x43: case 0x45:\n'
        '\tcase 0x48: case 0x49: case 0x4a: case 0x4b: case 0x4c:\n'
        '\tcase 0x50: case 0x51: case 0x52:\n'
        '\tcase 0x5d: case 0x5e: case 0x5f:\n'
        '\tcase 0x6f:\n'
        '\tcase 0x73: case 0x74: case 0x75: case 0x76: case 0x77: case 0x78:\n'
        '\t\treturn true;\n'
        '\tdefault:\n'
        '\t\treturn false;\n'
        '\t}\n'
        '}\n'
        '}\n'
        '#endif\n',
        'KRSCH_NSP_ENV_WRAP'
    )
    patch_file(
        sdl_main,
        '\tSDL_VERSION(&compiled);\n',
        '#if PPSSPP_PLATFORM(SWITCH)\n\thidSetNpadJoyHoldType(HidNpadJoyHoldType_Horizontal);\n#endif\n\tSDL_VERSION(&compiled);\n',
        'HidNpadJoyHoldType_Horizontal'
    )
    patch_file(
        sdl_main,
        '\tNativeInit(remain_argc, (const char **)remain_argv, path, external_dir, nullptr);\n',
        '#if PPSSPP_PLATFORM(SWITCH)\n'
        '\tResult romfsRc = romfsInit();\n'
        '\tfsdevMountSdmc();\n'
        '\tmkdir("sdmc:/switch", 0777);\n'
        '\tmkdir("sdmc:/switch/ppsspp", 0777);\n'
        '\tmkdir("sdmc:/switch/ppsspp/config", 0777);\n'
        '\tmkdir("sdmc:/switch/ppsspp/config/ppsspp", 0777);\n'
        '\tmkdir("sdmc:/switch/ppsspp/config/ppsspp/PSP", 0777);\n'
        '\tmkdir("sdmc:/switch/ppsspp/config/ppsspp/PSP/SAVEDATA", 0777);\n'
        '\tmkdir("sdmc:/switch/ppsspp/config/ppsspp/PSP/Cheats", 0777);\n'
        '\tmkdir("sdmc:/switch/ppsspp/config/ppsspp/PSP/SYSTEM", 0777);\n'
        '\tauto krschCopyFile = [](const char *src, const char *dst, bool overwrite) {\n'
        '\t\tif (!overwrite) {\n'
        '\t\t\tFILE *chk = fopen(dst, "rb");\n'
        '\t\t\tif (chk) { fclose(chk); return; }\n'
        '\t\t}\n'
        '\t\tFILE *in = fopen(src, "rb");\n'
        '\t\tif (!in) return;\n'
        '\t\tFILE *out = fopen(dst, "wb");\n'
        '\t\tif (out) {\n'
        '\t\t\tchar buf[4096]; size_t n;\n'
        '\t\t\twhile ((n = fread(buf, 1, sizeof(buf), in)) > 0) fwrite(buf, 1, n, out);\n'
        '\t\t\tfclose(out);\n'
        '\t\t}\n'
        '\t\tfclose(in);\n'
        '\t};\n'
        '\tkrschCopyFile("romfs:/assets/NPJH50691.ini", "sdmc:/switch/ppsspp/config/ppsspp/PSP/Cheats/NPJH50691.ini", false);\n'
        '\tkrschCopyFile("romfs:/assets/NPJH50691_ppsspp.ini", "sdmc:/switch/ppsspp/config/ppsspp/PSP/SYSTEM/NPJH50691_ppsspp.ini", true);\n'
        '\tkrschCopyFile("sdmc:/switch/ppsspp/assets/NPJH50691.ini", "sdmc:/switch/ppsspp/config/ppsspp/PSP/Cheats/NPJH50691.ini", false);\n'
        '\tkrschCopyFile("sdmc:/switch/ppsspp/assets/NPJH50691_ppsspp.ini", "sdmc:/switch/ppsspp/config/ppsspp/PSP/SYSTEM/NPJH50691_ppsspp.ini", true);\n'
        '\tbool isNspRomfs = false;\n'
        '\tconst char *krsch_argv[4] = { "sdmc:/switch/ppsspp/PPSSPP.nro", nullptr, nullptr, nullptr };\n'
        '\tint krsch_argc = 0;\n'
        '\tconst char **use_argv = (const char **)remain_argv;\n'
        '\tint use_argc = remain_argc;\n'
        '\tconst char *use_path = path;\n'
        '\tconst char *use_ext = external_dir;\n'
        '\tif (R_SUCCEEDED(romfsRc)) {\n'
        '\t\tFILE *af = fopen("romfs:/assets/ppge_atlas.zim", "rb");\n'
        '\t\tif (af) {\n'
        '\t\t\tfclose(af);\n'
        '\t\t\tisNspRomfs = true;\n'
        '\t\t\tchdir("sdmc:/switch/ppsspp/");\n'
        '\t\t\tuse_path = "sdmc:/switch/ppsspp/";\n'
        '\t\t\tuse_ext = "sdmc:/switch/ppsspp/";\n'
        '\t\t}\n'
        '\t}\n'
        '\tif (remain_argc <= 1) {\n'
        '\t\tstatic const char *kAutoBootPaths[] = {\n'
        '\t\t\t"romfs:/game.iso",\n'
        '\t\t\t"sdmc:/switch/krsch/game.iso",\n'
        '\t\t\t"sdmc:/switch/ppsspp/game.iso",\n'
        '\t\t};\n'
        '\t\tfor (const char *candidate : kAutoBootPaths) {\n'
        '\t\t\tFILE *tf = fopen(candidate, "rb");\n'
        '\t\t\tif (tf) {\n'
        '\t\t\t\tfclose(tf);\n'
        '\t\t\t\tkrsch_argv[0] = isNspRomfs ? "sdmc:/switch/ppsspp/PPSSPP.nro" : ((remain_argc >= 1 && remain_argv[0]) ? remain_argv[0] : "sdmc:/switch/ppsspp/PPSSPP.nro");\n'
        '\t\t\t\tkrsch_argv[1] = candidate;\n'
        '\t\t\t\tkrsch_argc = 2;\n'
        '\t\t\t\tuse_argv = krsch_argv;\n'
        '\t\t\t\tuse_argc = krsch_argc;\n'
        '\t\t\t\tbreak;\n'
        '\t\t\t}\n'
        '\t\t}\n'
        '\t}\n'
        '\tNativeInit(use_argc, use_argv, use_path, use_ext, nullptr);\n'
        '#else\n'
        '\tNativeInit(remain_argc, (const char **)remain_argv, path, external_dir, nullptr);\n'
        '#endif\n',
        'kAutoBootPaths'
    )

    # 5. Suppress "Press ESC to open the pause menu." OSD popup in UI/EmuScreen.cpp
    emu_screen = os.path.join(repo, "UI", "EmuScreen.cpp")
    if os.path.exists(emu_screen):
        with open(emu_screen, "r", encoding="utf-8") as f:
            es = f.read()
        if "KRSCH_HIDE_PAUSE_OSD" not in es:
            # Match any g_OSD.Show(...) call that references pause menu hint string
            new_es, n = re.subn(
                r'([ \t]*g_OSD\.Show\([^;]*Press\s+%s\s+to\s+open\s+the\s+pause\s+menu[^;]*;)',
                r'\t// KRSCH_HIDE_PAUSE_OSD: suppressed startup pause hint toast\n\t// \1',
                es,
                flags=re.IGNORECASE | re.DOTALL
            )
            if n == 0:
                # Fallback: match ShowPauseMessage or key/toast string "Press %s to open the pause menu."
                new_es, n = re.subn(
                    r'([ \t]*g_OSD\.Show\([^;]*pause\s+menu[^;]*;)',
                    r'\t// KRSCH_HIDE_PAUSE_OSD: suppressed startup pause hint toast\n\t// \1',
                    es,
                    flags=re.IGNORECASE | re.DOTALL
                )
            if n == 0:
                # Fallback 2: check showPauseMenuHint / "open the pause menu"
                new_es, n = re.subn(
                    r'(if\s*\([^\n]*pauseMenu[^\n]*\)\s*\{)',
                    r'// KRSCH_HIDE_PAUSE_OSD\n\tif (false) {',
                    es,
                    count=1
                )
            if n > 0:
                with open(emu_screen, "w", encoding="utf-8", newline="\n") as f:
                    f.write(new_es)
                print(f"[OK] Suppressed 'Press ESC to open the pause menu' in {emu_screen} ({n} hit(s))")
            else:
                print(f"[WARN] Could not find 'pause menu' OSD toast in {emu_screen}")
        else:
            print(f"[SKIP] Already suppressed pause OSD in {emu_screen}")

    # 6. Translate Japanese PSP system sceUtilityMsgDialog save/load prompts in Core/Dialog/PSPMsgDialog.cpp
    msg_dlg = os.path.join(repo, "Core", "Dialog", "PSPMsgDialog.cpp")
    if os.path.exists(msg_dlg):
        with open(msg_dlg, "r", encoding="utf-8") as f:
            md = f.read()
        if "KRSCH_TRANSLATE_MSGDIALOG" not in md:
            helper = (
                '\n// KRSCH_TRANSLATE_MSGDIALOG: translate Japanese save/load system dialog strings for NPJH50691\n'
                'static std::string KrschTranslateMsgDialog(const std::string &in) {\n'
                '\tif (in.empty()) return in;\n'
                '\tbool hasNonAscii = false;\n'
                '\tfor (unsigned char c : in) { if (c >= 0x80) { hasNonAscii = true; break; } }\n'
                '\tif (!hasNonAscii) return in;\n'
                '\tif (in.find("\\xe4\\xb8\\x8a\\xe6\\x9b\\xb8\\xe3\\x81\\x8d") != std::string::npos) {\n'
                '\t\tif (in.find("\\xe5\\xa4\\x89\\xe6\\x9b\\xb4") != std::string::npos)\n'
                '\t\t\treturn "Save data may have changed.\\nOverwrite existing save data?";\n'
                '\t\treturn "Overwrite existing save data?";\n'
                '\t}\n'
                '\tif (in.find("\\xe3\\x82\\xb9\\xe3\\x83\\xaa\\xe3\\x83\\xbc\\xe3\\x83\\x97") != std::string::npos)\n'
                '\t\treturn "System entered Sleep Mode.\\nFailed to load save data properly.";\n'
                '\tif (in.find("\\xe7\\xa0\\xb4\\xe6\\x90\\x8d") != std::string::npos)\n'
                '\t\treturn "Save data is corrupted.\\nFailed to load save data properly.";\n'
                '\tif (in.find("\\xe5\\xa4\\x89\\xe6\\x9b\\xb4") != std::string::npos)\n'
                '\t\treturn "Save data may have changed.\\nDo you want to save?";\n'
                '\tif (in.find("\\xe7\\xa9\\xba\\xe3\\x81\\x8d\\xe5\\xae\\xb9\\xe9\\x87\\x8f") != std::string::npos)\n'
                '\t\treturn "Not enough free space on Memory Stick.";\n'
                '\tif (in.find("\\xe5\\x89\\x8a\\xe9\\x99\\xa4") != std::string::npos)\n'
                '\t\treturn "Do you want to delete the save data?";\n'
                '\tif (in.find("\\xe5\\xae\\x8c\\xe4\\xba\\x86") != std::string::npos) {\n'
                '\t\tif (in.find("\\xe3\\x83\\xad\\xe3\\x83\\xbc\\xe3\\x83\\x89") != std::string::npos) return "Load completed.";\n'
                '\t\treturn "Save completed.";\n'
                '\t}\n'
                '\tif (in.find("\\xe5\\xa4\\xb1\\xe6\\x95\\x97") != std::string::npos) {\n'
                '\t\tif (in.find("\\xe3\\x83\\xad\\xe3\\x83\\xbc\\xe3\\x83\\x89") != std::string::npos) return "Failed to load data.";\n'
                '\t\treturn "Failed to save data.";\n'
                '\t}\n'
                '\tif (in.find("\\xe3\\x81\\x82\\xe3\\x82\\x8a\\xe3\\x81\\xbe\\xe3\\x81\\x9b\\xe3\\x82\\x93") != std::string::npos)\n'
                '\t\treturn "No save data found.";\n'
                '\tif (in.find("\\xe3\\x83\\xad\\xe3\\x83\\xbc\\xe3\\x83\\x89") != std::string::npos)\n'
                '\t\treturn "Do you want to load the save data?";\n'
                '\tif (in.find("\\xe3\\x82\\xbb\\xe3\\x83\\xbc\\xe3\\x83\\x96") != std::string::npos)\n'
                '\t\treturn "Do you want to save the data?";\n'
                '\treturn in;\n'
                '}\n'
            )
            # Insert helper right before PSPMsgDialog::Init
            m_init = re.search(r'(int\s+PSPMsgDialog::Init\s*\()', md)
            if m_init:
                md = md[:m_init.start()] + helper + "\n" + md[m_init.start():]
                # Replace messageDialog.string / messageDialog.message display in DisplayMessage
                md_new, n_rep = re.subn(
                    r'(DisplayMessage\s*\(\s*)(messageDialog\.string|messageDialog\.message)(\s*,)',
                    r'\1KrschTranslateMsgDialog(\2).c_str()\3',
                    md
                )
                if n_rep == 0:
                    # Also handle direct DrawText(messageDialog.string) or ConvertUTF8
                    md_new, n_rep = re.subn(
                        r'(std::string\s+\w+\s*=\s*)(messageDialog\.string)(\s*;)',
                        r'\1KrschTranslateMsgDialog(\2)\3',
                        md
                    )
                if n_rep == 0:
                    # Handle strncpy / messageDialog.string assignment inside Init()
                    md_new, n_rep = re.subn(
                        r'(messageDialog\.string\[sizeof\(messageDialog\.string\)\s*-\s*1\]\s*=\s*0;)',
                        r'\1\n\t{\n\t\tstd::string _tr = KrschTranslateMsgDialog(messageDialog.string);\n\t\tstrncpy(messageDialog.string, _tr.c_str(), sizeof(messageDialog.string) - 1);\n\t\tmessageDialog.string[sizeof(messageDialog.string) - 1] = 0;\n\t}',
                        md
                    )
                with open(msg_dlg, "w", encoding="utf-8", newline="\n") as f:
                    f.write(md_new)
                print(f"[OK] Patched PSPMsgDialog Japanese save translation ({n_rep} hook(s))")
            else:
                print(f"[WARN] Could not find PSPMsgDialog::Init in {msg_dlg}")
        else:
            print(f"[SKIP] Already patched {msg_dlg}")

    # 7. Register romfs:/assets inside the REAL #if PPSSPP_PLATFORM(SWITCH) block in UI/NativeApp.cpp
    native_app = os.path.join(repo, "UI", "NativeApp.cpp")
    if os.path.exists(native_app):
        patch_file(
            native_app,
            '#if PPSSPP_PLATFORM(SWITCH)\n\tPath assetPath = Path(user_data_path) / "assets";\n\tg_VFS.Register("", new DirectoryReader(assetPath));\n',
            '#if PPSSPP_PLATFORM(SWITCH)\n'
            '\t// KRSCH_ROMFS_ASSETS: ensure standalone NSP always finds ppge_atlas/font_atlas/flash0\n'
            '\tg_VFS.Register("", new DirectoryReader(Path("romfs:/assets")));\n'
            '\tg_VFS.Register("", new DirectoryReader(Path("sdmc:/switch/ppsspp/assets")));\n'
            '\tPath assetPath = Path(user_data_path) / "assets";\n'
            '\tg_VFS.Register("", new DirectoryReader(assetPath));\n',
            'KRSCH_ROMFS_ASSETS'
        )

    # 8. Fix Common/File/Path.cpp so Switch libnx device paths (sdmc:/..., romfs:/...) are absolute with root volume "sdmc:"
    #    Without this, File::CreateFullPath("sdmc:/.../PSP/SAVEDATA/NPJH50691...") treats path as relative and creates ZERO folders -> Unable to save!
    path_cpp = os.path.join(repo, "Common", "File", "Path.cpp")
    if os.path.exists(path_cpp):
        patch_file(
            path_cpp,
            '#endif\n\treturn Path("/");\n}\n\nbool Path::IsAbsolute() const {',
            '#endif\n'
            '#if PPSSPP_PLATFORM(SWITCH)\n'
            '\t// KRSCH_SWITCH_DEVOPTAB_ROOT: treat sdmc:/ and romfs:/ as absolute root volumes\n'
            '\tsize_t colonPos = path_.find(":/");\n'
            '\tif (colonPos != std::string::npos && colonPos > 0) {\n'
            '\t\treturn Path(path_.substr(0, colonPos + 1));\n'
            '\t}\n'
            '#endif\n'
            '\treturn Path("/");\n}\n\nbool Path::IsAbsolute() const {',
            'KRSCH_SWITCH_DEVOPTAB_ROOT'
        )
        patch_file(
            path_cpp,
            '#if PPSSPP_PLATFORM(WINDOWS)\n\telse if (path_.size() > 3 && path_[1] == \':\')\n\t\treturn true; // Windows path with drive letter\n#endif',
            '#if PPSSPP_PLATFORM(WINDOWS)\n\telse if (path_.size() > 3 && path_[1] == \':\')\n\t\treturn true; // Windows path with drive letter\n#elif PPSSPP_PLATFORM(SWITCH)\n\t// KRSCH_SWITCH_DEVOPTAB_ABS\n\telse if (path_.find(":/") != std::string::npos)\n\t\treturn true; // Switch libnx device prefix (sdmc:/, romfs:/)\n#endif',
            'KRSCH_SWITCH_DEVOPTAB_ABS'
        )

    # 8.5. Harden Common/MemArenaHorizon.cpp: use 128 MB backing buffer (PSP only needs ~66 MB) & log any SVC failure to sdmc:/switch/ppsspp/nsp_mem.log
    mem_arena = os.path.join(repo, "Common", "MemArenaHorizon.cpp")
    if os.path.exists(mem_arena):
        patch_file(
            mem_arena,
            'void MemArena::ReleaseSpace() {\n'
            '\tif (R_FAILED(svcUnmapProcessCodeMemory(envGetOwnProcessHandle(), (u64)memoryCodeBase, (u64)memorySrcBase, 0x10000000)))\n'
            '\t\tprintf("Failed to release view space...\\n");\n\n'
            '\tfree((void *)memorySrcBase);\n'
            '\tmemorySrcBase = 0;\n'
            '}\n\n'
            'void *MemArena::CreateView(s64 offset, size_t size, void *base) {\n'
            '\tResult rc = svcMapProcessMemory(base, envGetOwnProcessHandle(), (u64)(memoryCodeBase + offset), size);\n'
            '\tif (R_FAILED(rc)) {\n'
            '\t\tprintf("Fatal error creating the view... base: %p offset: %p size: %p src: %p err: %d\\n",\n'
            '\t\t\t   (void *)base, (void *)offset, (void *)size, (void *)(memoryCodeBase + offset), rc);\n'
            '\t} else {\n'
            '\t\tprintf("Created the view... base: %p offset: %p size: %p src: %p err: %d\\n",\n'
            '\t\t\t   (void *)base, (void *)offset, (void *)size, (void *)(memoryCodeBase + offset), rc);\n'
            '\t}\n\n'
            '\treturn base;\n'
            '}\n\n'
            'void MemArena::ReleaseView(s64 offset, void *view, size_t size) {\n'
            '\tif (R_FAILED(svcUnmapProcessMemory(view, envGetOwnProcessHandle(), (u64)(memoryCodeBase + offset), size)))\n'
            '\t\tprintf("Failed to unmap view...\\n");\n'
            '}\n\n'
            'u8 *MemArena::Find4GBBase() {\n'
            '\tmemorySrcBase = (uintptr_t)memalign(0x1000, 0x10000000);\n\n'
            '\tif (!memoryBase)\n'
            '\t\tmemoryBase = (uintptr_t)ReserveVirtmem(0x10000000, false);\n\n'
            '\tif (!memoryCodeBase)\n'
            '\t\tmemoryCodeBase = (uintptr_t)ReserveVirtmem(0x10000000, true);\n\n'
            '\tif (R_FAILED(svcMapProcessCodeMemory(envGetOwnProcessHandle(), (u64)memoryCodeBase, (u64)memorySrcBase, 0x10000000)))\n'
            '\t\tprintf("Failed to map memory...\\n");\n'
            '\tif (R_FAILED(svcSetProcessMemoryPermission(envGetOwnProcessHandle(), memoryCodeBase, 0x10000000, Perm_Rx)))\n'
            '\t\tprintf("Failed to set perms...\\n");\n\n'
            '\treturn (u8 *)memoryBase;\n'
            '}',
            '// KRSCH_MEMARENA_HARDEN: NRO uses svcMapProcessMemory; standalone NSP (proc==0) uses svcCreateSharedMemory + svcMapSharedMemory\n'
            'static constexpr size_t kKrschArenaBackingSize = 0x08000000;\n'
            'static bool s_krschUseShm = false;\n'
            'struct KrschShmEntry { s64 offset; size_t size; Handle handle; };\n'
            'static KrschShmEntry s_krschShm[32];\n'
            'static int s_krschShmCount = 0;\n'
            'static void krschMemLog(const char *fmt, ...) {\n'
            '\tFILE *f = fopen("sdmc:/switch/ppsspp/nsp_mem.log", "a");\n'
            '\tif (!f) return;\n'
            '\tva_list ap; va_start(ap, fmt); vfprintf(f, fmt, ap); va_end(ap);\n'
            '\tfclose(f);\n'
            '}\n\n'
            'static Handle krschGetOrCreateShm(s64 offset, size_t size) {\n'
            '\tfor (int i = 0; i < s_krschShmCount; ++i) {\n'
            '\t\tif (s_krschShm[i].offset == offset && s_krschShm[i].size == size) {\n'
            '\t\t\treturn s_krschShm[i].handle;\n'
            '\t\t}\n'
            '\t}\n'
            '\tif (s_krschShmCount >= 32) return INVALID_HANDLE;\n'
            '\tHandle h = INVALID_HANDLE;\n'
            '\tResult rc = svcCreateSharedMemory(&h, size, Perm_Rw, Perm_Rw);\n'
            '\tif (R_FAILED(rc)) {\n'
            '\t\tkrschMemLog("svcCreateSharedMemory FAIL off=0x%llx sz=0x%zx rc=0x%x\\n", (unsigned long long)offset, size, (unsigned)rc);\n'
            '\t\treturn INVALID_HANDLE;\n'
            '\t}\n'
            '\ts_krschShm[s_krschShmCount++] = { offset, size, h };\n'
            '\treturn h;\n'
            '}\n\n'
            'void MemArena::ReleaseSpace() {\n'
            '\tif (s_krschUseShm) {\n'
            '\t\tfor (int i = 0; i < s_krschShmCount; ++i) {\n'
            '\t\t\tif (s_krschShm[i].handle != INVALID_HANDLE) svcCloseHandle(s_krschShm[i].handle);\n'
            '\t\t}\n'
            '\t\ts_krschShmCount = 0;\n'
            '\t\treturn;\n'
            '\t}\n'
            '\tif (memorySrcBase && memoryCodeBase) {\n'
            '\t\tsvcUnmapProcessCodeMemory(envGetOwnProcessHandle(), (u64)memoryCodeBase, (u64)memorySrcBase, kKrschArenaBackingSize);\n'
            '\t}\n'
            '\tfree((void *)memorySrcBase);\n'
            '\tmemorySrcBase = 0;\n'
            '}\n\n'
            'void *MemArena::CreateView(s64 offset, size_t size, void *base) {\n'
            '\tif (s_krschUseShm) {\n'
            '\t\tHandle h = krschGetOrCreateShm(offset, size);\n'
            '\t\tResult rc = (h != INVALID_HANDLE) ? svcMapSharedMemory(h, base, size, Perm_Rw) : MAKERESULT(Module_Kernel, 114);\n'
            '\t\tif (R_FAILED(rc)) {\n'
            '\t\t\tkrschMemLog("ShmCreateView FAIL h=0x%x base=%p off=0x%llx sz=0x%zx rc=0x%x\\n",\n'
            '\t\t\t\t(unsigned)h, base, (unsigned long long)offset, size, (unsigned)rc);\n'
            '\t\t}\n'
            '\t\treturn base;\n'
            '\t}\n'
            '\tHandle proc = envGetOwnProcessHandle();\n'
            '\tResult rc = svcMapProcessMemory(base, proc, (u64)(memoryCodeBase + offset), size);\n'
            '\tif (R_FAILED(rc)) {\n'
            '\t\tkrschMemLog("CreateView FAIL proc=0x%x base=%p off=0x%llx sz=0x%zx src=%p rc=0x%x\\n",\n'
            '\t\t\t(unsigned)proc, base, (unsigned long long)offset, size, (void *)(memoryCodeBase + offset), (unsigned)rc);\n'
            '\t}\n'
            '\treturn base;\n'
            '}\n\n'
            'void MemArena::ReleaseView(s64 offset, void *view, size_t size) {\n'
            '\tif (s_krschUseShm) {\n'
            '\t\tfor (int i = 0; i < s_krschShmCount; ++i) {\n'
            '\t\t\tif (s_krschShm[i].offset == offset && s_krschShm[i].size == size) {\n'
            '\t\t\t\tsvcUnmapSharedMemory(s_krschShm[i].handle, view, size);\n'
            '\t\t\t\tbreak;\n'
            '\t\t\t}\n'
            '\t\t}\n'
            '\t\treturn;\n'
            '\t}\n'
            '\tsvcUnmapProcessMemory(view, envGetOwnProcessHandle(), (u64)(memoryCodeBase + offset), size);\n'
            '}\n\n'
            'u8 *MemArena::Find4GBBase() {\n'
            '\tif (!memoryBase)\n'
            '\t\tmemoryBase = (uintptr_t)ReserveVirtmem(0x10000000, false);\n'
            '\tHandle proc = envGetOwnProcessHandle();\n'
            '\tif (proc == INVALID_HANDLE) {\n'
            '\t\ts_krschUseShm = true;\n'
            '\t\treturn (u8 *)memoryBase;\n'
            '\t}\n'
            '\ts_krschUseShm = false;\n'
            '\tmemorySrcBase = (uintptr_t)memalign(0x1000, kKrschArenaBackingSize);\n'
            '\tif (!memoryCodeBase)\n'
            '\t\tmemoryCodeBase = (uintptr_t)ReserveVirtmem(kKrschArenaBackingSize, true);\n'
            '\tResult rc1 = svcMapProcessCodeMemory(proc, (u64)memoryCodeBase, (u64)memorySrcBase, kKrschArenaBackingSize);\n'
            '\tResult rc2 = svcSetProcessMemoryPermission(proc, memoryCodeBase, kKrschArenaBackingSize, Perm_Rx);\n'
            '\tif (R_FAILED(rc1) || R_FAILED(rc2) || !memorySrcBase || !memoryBase || !memoryCodeBase) {\n'
            '\t\tkrschMemLog("Find4GBBase proc=0x%x src=%p base=%p code=%p rc1=0x%x rc2=0x%x\\n",\n'
            '\t\t\t(unsigned)proc, (void *)memorySrcBase, (void *)memoryBase, (void *)memoryCodeBase, (unsigned)rc1, (unsigned)rc2);\n'
            '\t}\n'
            '\treturn (u8 *)memoryBase;\n'
            '}',
            'KRSCH_MEMARENA_HARDEN'
        )
        patch_file(
            mem_arena,
            '#include <stdio.h>\n',
            '#include <stdio.h>\n#include <stdarg.h>\n',
            '#include <stdarg.h>'
        )

    # 9. Wrap envGetOwnProcessHandle & envIsSyscallHinted for standalone NSP (NSO) in CMakeLists.txt
    cmake_lists = os.path.join(repo, "CMakeLists.txt")
    if os.path.exists(cmake_lists):
        with open(cmake_lists, "r", encoding="utf-8") as f:
            cm = f.read()
        if "KRSCH_NSP_ENV_WRAP" not in cm:
            cm += (
                "\n# KRSCH_NSP_ENV_WRAP: provide real own process handle & krsch.json syscall hints for standalone NSP\n"
                "if(TARGET PPSSPPSDL)\n"
                "\ttarget_link_options(PPSSPPSDL PRIVATE -Wl,--wrap=envGetOwnProcessHandle -Wl,--wrap=envIsSyscallHinted)\n"
                "endif()\n"
            )
            with open(cmake_lists, "w", encoding="utf-8", newline="\n") as f:
                f.write(cm)
            print(f"[OK] Added --wrap linker flags to {cmake_lists}")
        else:
            print(f"[SKIP] Already patched {cmake_lists}")

    print("\nAll KamenRider2P Switch patches applied cleanly!")

if __name__ == "__main__":
    main()
