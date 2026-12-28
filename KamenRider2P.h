#pragma once

#include <cstdio>
#include <cstring>
#include "Common/CommonTypes.h"
#include "Common/System/System.h"
#include "Core/System.h"
#include "Core/ELF/ParamSFO.h"
#include "Core/MemMap.h"
#include "Core/MIPS/MIPS.h"
#include "Core/CoreTiming.h"
#include "Core/HLE/sceCtrl.h"

#if PPSSPP_PLATFORM(SWITCH)
#include <switch.h>
#endif

namespace KamenRider2P {

static constexpr u32 ADDR_RAW_CTRL_TEMP  = 0x08a78234; // 5-sample temp buffer read by 0x08880244
static constexpr u32 ADDR_RAW_CTRL_P1    = 0x08a78284; // raw_ctrl_buf[0] (5 samples = 0x50 bytes)
static constexpr u32 ADDR_RAW_CTRL_P2    = 0x08a782d4; // raw_ctrl_buf[1] (5 samples = 0x50 bytes)
static constexpr u32 ADDR_PAD1_PORT      = 0x08ad9aca;
static constexpr u32 ADDR_GLOBAL_FLAGS   = 0x08ad8d40; // *(0x78 + 0x00): bit 0x2000 = in-game Pause Menu active
static constexpr u32 ADDR_GAME_MODE      = 0x08ad8d4c; // *(0x78 + 0x0c): 2=Arcade, 3=2P, 4=Free, 6=Train, 15=Story
static constexpr u32 ADDR_CTRL_STATE     = 0x08ad8d50; // *(0x78 + 0x10): 3=2d/title, 5=2d/chrsel, 7=battle, 11=net/n_lobby
static constexpr u32 ADDR_PAD_INIT_SH    = 0x088804e8; // sh $a0, 0x6a($a1) = 0xa4a4006a
static constexpr u32 ADDR_FIGHTER_IS_CPU = 0x088d7324; // sw $a0, 0x1f2c($s0) = 0xae041f2c
static constexpr u32 ADDR_F04_SW         = 0x088d68bc; // sw $a1, 0x0004($s0) = 0xae050004 (was -1 for P2 in Free Battle!)
static constexpr u32 ADDR_F0C_LW         = 0x088d68c0; // lw $a1, 0x000c($s0) = 0x8e05000c (0 for P1, 1 for P2!)
static constexpr u32 ADDR_CTRL_TYPE_P1   = 0x08ada08c; // control_type[0] (0=Type A, 1=Type B)
static constexpr u32 ADDR_CTRL_TYPE_P2   = 0x08ada090; // control_type[1] (must be 0 or 1)

static constexpr u32 INSN_PAD_INIT_ORIG  = 0xa4a4006a;
static constexpr u32 INSN_NOP            = 0x00000000;
static constexpr u32 INSN_CPU_ORIG       = 0xae041f2c;
static constexpr u32 INSN_CPU_HUMAN      = 0xae001f2c; // sw $zero, 0x1f2c($s0)
static constexpr u32 INSN_SW_A1_04       = 0xae050004;
static constexpr u32 INSN_LW_A1_0C       = 0x8e05000c;

#if PPSSPP_PLATFORM(SWITCH)
static bool g_padsInitialized = false;
static PadState g_padHandheld;
static PadState g_padSlots[4];
static PadState *g_activeP1 = nullptr;
static PadState *g_activeP2 = nullptr;
static bool g_pauseComboHeld = false;
static bool g_cachedP2Connected = false;
static u64  g_lastPadPollUs = 0;
#endif

static bool g_ctrlSeqPatched = false;
static bool g_is2PMode = false;
static u32  g_ctrlSeqAddr = 0;

// Track ALL copies of 2d/chrsel/0000.seq in RAM (both cmn/1000.fpk AND 2d/chrsel/0000.fpk load identical copies!)
static constexpr int MAX_CHRSEL_COPIES = 4;
static u32  g_chrselPatchedBases[MAX_CHRSEL_COPIES] = { 0, 0, 0, 0 };
static u32  g_chrselTurnAddrs[MAX_CHRSEL_COPIES] = { 0, 0, 0, 0 };
static int  g_chrselCopyCount = 0;
static int  g_chrselScansAfterFound = 0;
static u32  g_chrselLastScanFrame = 0;

// In-game Pause Menu owner tracking (0 = P1, 1 = P2) + safe team-head swap for P2 Move List
static int  g_pauseOwner = 0;
static bool g_teamsSwappedForPause = false;
static u32  g_savedTeam0 = 0;
static u32  g_savedTeam1 = 0;
static u32  g_frameCounter = 0;

// Detect Kamen Rider: Chou Climax Heroes by Disc ID OR relocated EBOOT instructions in PSP RAM.
inline bool IsTargetGame() {
	if (g_paramSFO.GetDiscID() == "NPJH50691") {
		return Memory::IsValidAddress(ADDR_PAD_INIT_SH) && Memory::IsValidAddress(ADDR_FIGHTER_IS_CPU);
	}
	if (!Memory::IsValidAddress(ADDR_PAD_INIT_SH) || !Memory::IsValidAddress(ADDR_FIGHTER_IS_CPU)) {
		return false;
	}
	u32 padInsn = Memory::Read_U32(ADDR_PAD_INIT_SH);
	u32 cpuInsn = Memory::Read_U32(ADDR_FIGHTER_IS_CPU);
	bool padOk = (padInsn == INSN_PAD_INIT_ORIG || padInsn == INSN_NOP);
	bool cpuOk = (cpuInsn == INSN_CPU_ORIG || cpuInsn == INSN_CPU_HUMAN);
	return padOk && cpuOk;
}

#if PPSSPP_PLATFORM(SWITCH)
inline void InitSwitchPads() {
	if (g_padsInitialized) return;
	padConfigureInput(4, HidNpadStyleSet_NpadStandard);
	hidSetNpadJoyHoldType(HidNpadJoyHoldType_Horizontal);
	padInitialize(&g_padHandheld, HidNpadIdType_Handheld);
	for (int i = 0; i < 4; ++i) {
		padInitialize(&g_padSlots[i], static_cast<HidNpadIdType>(HidNpadIdType_No1 + i));
	}
	g_padsInitialized = true;
}

inline bool UpdateAndCheckPlayer2() {
	InitSwitchPads();
	u64 nowUs = CoreTiming::GetGlobalTimeUs();
	if (g_lastPadPollUs != 0 && nowUs >= g_lastPadPollUs && (nowUs - g_lastPadPollUs) < 4000ULL) {
		return g_cachedP2Connected;
	}
	g_lastPadPollUs = nowUs;

	padUpdate(&g_padHandheld);
	const bool hh = padIsConnected(&g_padHandheld);

	PadState *ext[4];
	int extCount = 0;
	for (int i = 0; i < 4; ++i) {
		padUpdate(&g_padSlots[i]);
		if (padIsConnected(&g_padSlots[i])) {
			ext[extCount++] = &g_padSlots[i];
		}
	}

	// L3 + R3 on ANY full controller, OR (Minus + StickL) / (Plus + StickR) on single horizontal Joy-Con opens PPSSPP Pause Menu
	constexpr u64 kPauseCombo = HidNpadButton_StickL | HidNpadButton_StickR;
	constexpr u64 kPauseComboJoyL = HidNpadButton_Minus | HidNpadButton_StickL;
	constexpr u64 kPauseComboJoyR = HidNpadButton_Plus | HidNpadButton_StickR;
	auto isPausePressed = [&](const PadState &p) -> bool {
		const u64 btn = padGetButtons(&p);
		if ((btn & kPauseCombo) == kPauseCombo) return true;
		const u32 st = padGetStyleSet(&p);
		if ((st & HidNpadStyleTag_NpadJoyLeft) && (btn & kPauseComboJoyL) == kPauseComboJoyL) return true;
		if ((st & HidNpadStyleTag_NpadJoyRight) && (btn & kPauseComboJoyR) == kPauseComboJoyR) return true;
		return false;
	};
	bool comboNow = hh && isPausePressed(g_padHandheld);
	for (int i = 0; i < extCount && !comboNow; ++i) {
		if (isPausePressed(*ext[i])) {
			comboNow = true;
		}
	}
	if (comboNow && !g_pauseComboHeld) {
		System_PostUIMessage(UIMessage::REQUEST_GAME_PAUSE);
	}
	g_pauseComboHeld = comboNow;

	if (extCount >= 2) {
		g_activeP1 = ext[0];
		g_activeP2 = ext[1];
		g_cachedP2Connected = true;
		return true;
	}
	if (hh && extCount == 1) {
		g_activeP1 = &g_padHandheld;
		g_activeP2 = ext[0];
		g_cachedP2Connected = true;
		return true;
	}
	g_activeP1 = hh ? &g_padHandheld : (extCount == 1 ? ext[0] : nullptr);
	g_activeP2 = nullptr;
	g_cachedP2Connected = false;
	return false;
}

// Convert Switch analog stick [-32768..32767] to PSP [0..255] (128 = center, Y inverted).
inline u8 StickAxisToPSP(s32 val, bool invert) {
	if (invert) val = -val;
	s32 scaled = ((val + 32768) * 255) / 65535;
	if (scaled < 0) scaled = 0;
	if (scaled > 255) scaled = 255;
	return static_cast<u8>(scaled);
}

inline void ReadSwitchPadToPSP(const PadState &pad, u32 &outButtons, u8 &outLx, u8 &outLy) {
	outButtons = 0;
	outLx = 128;
	outLy = 128;

	const u64 b = padGetButtons(&pad);
	const u32 style = padGetStyleSet(&pad);

	if (style & HidNpadStyleTag_NpadJoyLeft) {
		// Left Joy-Con held horizontally (rotated 90 deg CCW: SL/SR on top, stick on left, 4 buttons on right)
		if (b & HidNpadButton_Right)  outButtons |= CTRL_TRIANGLE; // Top
		if (b & HidNpadButton_Up)     outButtons |= CTRL_SQUARE;   // Left
		if (b & HidNpadButton_Left)   outButtons |= CTRL_CROSS;    // Bottom
		if (b & HidNpadButton_Down)   outButtons |= CTRL_CIRCLE;   // Right
		if (b & (HidNpadButton_LeftSL | HidNpadButton_L | HidNpadButton_ZL)) outButtons |= CTRL_LTRIGGER;
		if (b & HidNpadButton_LeftSR) outButtons |= CTRL_RTRIGGER;
		if (b & HidNpadButton_Minus)  outButtons |= CTRL_START;
		if (b & HidNpadButton_StickL) outButtons |= CTRL_SELECT;

		// Rotate stick 90 deg CCW -> D-pad only (keep PSP analog centered at 128,128)
		HidAnalogStickState st = padGetStickPos(&pad, 0);
		u8 sx = StickAxisToPSP(-static_cast<s32>(st.y), false);
		u8 sy = StickAxisToPSP(static_cast<s32>(st.x), true);
		if (sy < 64)  outButtons |= CTRL_UP;
		if (sy > 192) outButtons |= CTRL_DOWN;
		if (sx < 64)  outButtons |= CTRL_LEFT;
		if (sx > 192) outButtons |= CTRL_RIGHT;
	} else if (style & HidNpadStyleTag_NpadJoyRight) {
		// Right Joy-Con held horizontally (rotated 90 deg CW: SL/SR on top, stick on left, ABXY on right)
		if (b & HidNpadButton_Y)       outButtons |= CTRL_TRIANGLE; // Top
		if (b & HidNpadButton_B)       outButtons |= CTRL_SQUARE;   // Left
		if (b & HidNpadButton_A)       outButtons |= CTRL_CROSS;    // Bottom
		if (b & HidNpadButton_X)       outButtons |= CTRL_CIRCLE;   // Right
		if (b & HidNpadButton_RightSL) outButtons |= CTRL_LTRIGGER;
		if (b & (HidNpadButton_RightSR | HidNpadButton_R | HidNpadButton_ZR)) outButtons |= CTRL_RTRIGGER;
		if (b & HidNpadButton_Plus)    outButtons |= CTRL_START;
		if (b & HidNpadButton_StickR)  outButtons |= CTRL_SELECT;

		// Rotate stick 90 deg CW -> D-pad only (keep PSP analog centered at 128,128)
		HidAnalogStickState st = padGetStickPos(&pad, 1);
		u8 sx = StickAxisToPSP(static_cast<s32>(st.y), false);
		u8 sy = StickAxisToPSP(-static_cast<s32>(st.x), true);
		if (sy < 64)  outButtons |= CTRL_UP;
		if (sy > 192) outButtons |= CTRL_DOWN;
		if (sx < 64)  outButtons |= CTRL_LEFT;
		if (sx > 192) outButtons |= CTRL_RIGHT;
	} else {
		if (b & HidNpadButton_X)     outButtons |= CTRL_TRIANGLE;
		if (b & HidNpadButton_Y)     outButtons |= CTRL_SQUARE;
		if (b & HidNpadButton_B)     outButtons |= CTRL_CROSS;
		if (b & HidNpadButton_A)     outButtons |= CTRL_CIRCLE;
		if (b & (HidNpadButton_L | HidNpadButton_ZL)) outButtons |= CTRL_LTRIGGER;
		if (b & (HidNpadButton_R | HidNpadButton_ZR)) outButtons |= CTRL_RTRIGGER;
		if (b & HidNpadButton_Plus)  outButtons |= CTRL_START;
		if (b & HidNpadButton_Minus) outButtons |= CTRL_SELECT;
		if (b & HidNpadButton_Up)    outButtons |= CTRL_UP;
		if (b & HidNpadButton_Down)  outButtons |= CTRL_DOWN;
		if (b & HidNpadButton_Left)  outButtons |= CTRL_LEFT;
		if (b & HidNpadButton_Right) outButtons |= CTRL_RIGHT;

		HidAnalogStickState st = padGetStickPos(&pad, 0);
		outLx = StickAxisToPSP(st.x, false);
		outLy = StickAxisToPSP(st.y, true);
	}
}
#else
inline bool UpdateAndCheckPlayer2() { return false; }
#endif

inline u32 GetScanEndAddr() {
	return Memory::IsValidAddress(0x0bfe0000) ? 0x0bfe0000 : 0x09fe0000;
}

inline void PatchCtrlSeqInRAM() {
	if (g_ctrlSeqPatched) return;
	const u32 startAddr = 0x08c00000;
	const u32 endAddr = GetScanEndAddr();
	if (endAddr <= startAddr + 0x40 || !Memory::IsValidAddress(startAddr) || !Memory::IsValidAddress(endAddr - 4)) return;
	const u8 *rawPtr = Memory::GetPointer(startAddr);
	if (!rawPtr) return;
	const u32 *ram = reinterpret_cast<const u32 *>(rawPtr);
	const u32 wordCount = (endAddr - startAddr - 0x20) >> 2;
	for (u32 i = 0; i < wordCount; ++i) {
		if (ram[i] == 0x00001480 &&
		    ram[i + 1] == 0x00001688 &&
		    ram[i + 2] == 0x00001894 &&
		    ram[i + 3] == 0x000018cc &&
		    ram[i + 6] == 0x00001a28) {
			const u32 addr = startAddr + (i << 2);
			const u32 patchB24 = addr - 0x03e8;
			if (Memory::IsValidAddress(patchB24 + 0x30) &&
			    Memory::Read_U32(patchB24) == 0x00781804 &&
			    Memory::Read_U32(patchB24 + 0x20) == 0x00780104 &&
			    Memory::Read_U32(patchB24 + 0x2c) == 0x0000000b) {
				Memory::Write_U32(0x00780104, patchB24 + 0x00);
				Memory::Write_U32(0x0000000c, patchB24 + 0x04);
				Memory::Write_U32(0x0000003f, patchB24 + 0x08);
				Memory::Write_U32(0x00000004, patchB24 + 0x0c);
				Memory::Write_U32(0x00700104, patchB24 + 0x10);
				Memory::Write_U32(0x00000910, patchB24 + 0x14);
				Memory::Write_U32(0x0000003f, patchB24 + 0x18);
				Memory::Write_U32(0x00000001, patchB24 + 0x1c);
				Memory::Write_U32(0x00003201, patchB24 + 0x20);
				Memory::Write_U32(0x0000066c, patchB24 + 0x24);
			}
			Memory::Write_U32(0x00001480, addr + 0x18);
			g_ctrlSeqPatched = true;
			g_ctrlSeqAddr = addr;
			return;
		}
	}
}

// Scan PSP RAM (fast native pointer loop) and patch ALL copies of 2d/chrsel/0000.seq
// so Controller 2 ALWAYS gets exclusive control during P2's turn (turn == 2 or 3).
inline void PatchChrselSeqInRAM() {
	const u32 startAddr = 0x08c00000;
	const u32 endAddr = GetScanEndAddr();
	if (endAddr <= startAddr + 0x900 || !Memory::IsValidAddress(startAddr) || !Memory::IsValidAddress(endAddr - 4)) return;
	const u8 *rawPtr = Memory::GetPointer(startAddr);
	if (!rawPtr) return;
	const u32 *ram = reinterpret_cast<const u32 *>(rawPtr);
	const u32 wordCount = (endAddr - startAddr - 0x880) >> 2;
	for (u32 i = 0; i < wordCount; ++i) {
		if (ram[i] == 0x03020503 &&
		    ram[i + 1] == 0x6c020104 &&
		    ram[i + 2] == 0x00000018 &&
		    ram[i + 3] == 0x00003c01 &&
		    ram[i + 4] == 0x000139c0 &&
		    (ram[i + 7] == 0x00046418 || ram[i + 7] == 0x0000f630) &&
		    (ram[i + 11] == 0x00046418 || ram[i + 11] == 0x0000f630) &&
		    ram[i + 16] == 0x00720304) {
			const u32 addr = startAddr + (i << 2);
			const u32 chrselBase = addr - 0x463d8;
			const u32 caveAddr = chrselBase + 0x0f630;
			const u32 turnAddr = chrselBase + 0x0f69c;
			if (!Memory::IsValidAddress(caveAddr + 0x70)) continue;
			u32 caveMagic = Memory::Read_U32(caveAddr);
			if (caveMagic != 0x5f67736d && caveMagic != 0x03020503) continue;

			// Track this copy if not already recorded
			bool alreadyTracked = false;
			for (int k = 0; k < g_chrselCopyCount; ++k) {
				if (g_chrselPatchedBases[k] == addr) {
					alreadyTracked = true;
					break;
				}
			}
			if (!alreadyTracked && g_chrselCopyCount < MAX_CHRSEL_COPIES) {
				g_chrselPatchedBases[g_chrselCopyCount] = addr;
				g_chrselTurnAddrs[g_chrselCopyCount] = turnAddr;
				g_chrselCopyCount++;
			}

			// Skip rewriting if already patched
			if (Memory::Read_U32(addr + 0x1c) == 0x0000f630 && caveMagic == 0x03020503) {
				continue;
			}

			// 1. Write 11-word turn-tracker cave at msg_chrsel_net (0x0f630)
			Memory::Write_U32(0x03020503, caveAddr + 0x00);
			Memory::Write_U32(0x6c020104, caveAddr + 0x04);
			Memory::Write_U32(0x0000000c, caveAddr + 0x08);
			Memory::Write_U32(0x3f130a09, caveAddr + 0x0c);
			Memory::Write_U32(0x0000f69c, caveAddr + 0x10);
			Memory::Write_U32(0x00530104, caveAddr + 0x14);
			Memory::Write_U32(0x00000000, caveAddr + 0x18);
			Memory::Write_U32(0x00000002, caveAddr + 0x1c);
			Memory::Write_U32(0x03020603, caveAddr + 0x20);
			Memory::Write_U32(0x00003201, caveAddr + 0x24);
			Memory::Write_U32(0x00046418, caveAddr + 0x28);

			Memory::Write_U32(0x00000000, turnAddr);

			// 2. Redirect grid input branch targets -> cave 0x0f630
			Memory::Write_U32(0x0000f630, addr + 0x1c);
			Memory::Write_U32(0x0000f630, addr + 0x2c);

			// 3. Stage Select reset cave at 0x0f660 (returns control to P1 for Stage Select)
			if (Memory::IsValidAddress(chrselBase + 0x3b6a0) &&
			    Memory::Read_U32(chrselBase + 0x3b688) == 0x0003b6ac &&
			    Memory::Read_U32(chrselBase + 0x3b698) == 0x0003b6ac) {
				const u32 stageCave = chrselBase + 0x0f660;
				Memory::Write_U32(0x3f130a09, stageCave + 0x00);
				Memory::Write_U32(0x0000f69c, stageCave + 0x04);
				Memory::Write_U32(0x00530104, stageCave + 0x08);
				Memory::Write_U32(0x00000000, stageCave + 0x0c);
				Memory::Write_U32(0x0000003f, stageCave + 0x10);
				Memory::Write_U32(0x00000000, stageCave + 0x14);
				Memory::Write_U32(0x00003201, stageCave + 0x18);
				Memory::Write_U32(0x0003b6ac, stageCave + 0x1c);
				Memory::Write_U32(0x0000f660, chrselBase + 0x3b688);
				Memory::Write_U32(0x0000f660, chrselBase + 0x3b698);
			}

			// 4. Replace CPU cursor badge & palette with Wii-style red "2P" badge & palette
			if (Memory::IsValidAddress(chrselBase + 0x4e888) &&
			    Memory::Read_U32(chrselBase + 0x4e870) == 0x00780204 &&
			    Memory::Read_U32(chrselBase + 0x4e87c) == 0x00000004 &&
			    Memory::Read_U32(chrselBase + 0x4e884) == 0x0004e940) {
				Memory::Write_U32(0x0004e8b8, chrselBase + 0x4e884);
			}
			if (Memory::IsValidAddress(chrselBase + 0x3e900)) {
				if (Memory::Read_U32(chrselBase + 0x1b7e8) == 0x000036a0) {
					Memory::Write_U32(0x00003660, chrselBase + 0x1b7e8);
				}
				if (Memory::Read_U32(chrselBase + 0x3e8fc) == 0x0001b7e0) {
					Memory::Write_U32(0x0001b7d0, chrselBase + 0x3e8fc);
				}
				if (Memory::Read_U32(chrselBase + 0x3e8f0) == 0x000185b0) {
					Memory::Write_U32(0x00018560, chrselBase + 0x3e8f0);
				}
				for (u32 off = 0; off < 0x50; off += 4) {
					Memory::Write_U32(Memory::Read_U32(chrselBase + 0x18560 + off), chrselBase + 0x185b0 + off);
				}
			}
		}
	}
}

inline u32 GetTeamTableBase() {
	if (!Memory::IsValidAddress(0x088d6410)) return 0;
	u32 hi = (Memory::Read_U32(0x088d6404) & 0xFFFFu) << 16;
	s32 lo = static_cast<s16>(Memory::Read_U32(0x088d640c) & 0xFFFFu);
	return static_cast<u32>(static_cast<s32>(hi) + lo);
}

inline u32 GetFighterPtr(u32 teamIdx) {
	u32 base = GetTeamTableBase();
	if (!base) return 0;
	u32 headAddr = base + teamIdx * 4u;
	if (!Memory::IsValidAddress(headAddr)) return 0;
	u32 sentinel = Memory::Read_U32(headAddr);
	if (sentinel < 0x08800000u || sentinel >= 0x0c000000u || !Memory::IsValidAddress(sentinel + 0x10u)) return 0;
	u32 node = Memory::Read_U32(sentinel + 0x0cu);
	if (node < 0x08800000u || node >= 0x0c000000u || !Memory::IsValidAddress(node + 0x10u)) return 0;
	u32 fighter = Memory::Read_U32(node + 0x00u);
	if (fighter < 0x08800000u || fighter >= 0x0c000000u || !Memory::IsValidAddress(fighter + 0x2020u)) return 0;
	if (Memory::Read_U32(fighter + 0x2010u) != node) return 0;
	if (Memory::Read_U32(fighter + 0x000cu) != teamIdx) return 0;
	return fighter;
}

inline void RestoreTeamsIfSwapped() {
	if (!g_teamsSwappedForPause) return;
	u32 base = GetTeamTableBase();
	if (base && Memory::IsValidAddress(base + 4)) {
		Memory::Write_U32(g_savedTeam0, base + 0);
		Memory::Write_U32(g_savedTeam1, base + 4);
	}
	g_teamsSwappedForPause = false;
}

inline bool IsBattlePaused() {
	if (!Memory::IsValidAddress(ADDR_GLOBAL_FLAGS)) return false;
	return (Memory::Read_U32(ADDR_GLOBAL_FLAGS) & 0x2000u) != 0;
}

inline void TickPatches(bool p2Connected) {
	// 1. Unlock pad[1] in PAD_INIT
	if (Memory::Read_U32(ADDR_PAD_INIT_SH) == INSN_PAD_INIT_ORIG) {
		RestoreTeamsIfSwapped();
		Memory::Write_U32(INSN_NOP, ADDR_PAD_INIT_SH);
		currentMIPS->InvalidateICache(ADDR_PAD_INIT_SH, 4);
		g_ctrlSeqPatched = false;
		g_is2PMode = false;
		g_ctrlSeqAddr = 0;
		g_chrselCopyCount = 0;
		g_pauseOwner = 0;
	}
	Memory::Write_U16(0, ADDR_PAD1_PORT);

	// 2. Track whether user entered Main Menu "2P" (game_mode==3) vs CPU modes
	const u32 curGameMode = Memory::Read_U32(ADDR_GAME_MODE);
	const u32 curCtrlState = Memory::Read_U32(ADDR_CTRL_STATE);
	if (curGameMode == 3) {
		g_is2PMode = true;
	} else if (curCtrlState == 3) {
		g_is2PMode = false;
	}

	const bool wantP2Human = g_is2PMode && p2Connected;
	const bool isPaused = (curCtrlState == 7) && IsBattlePaused();

	// 3. In-game Pause Menu owner + P2 Move List team-head swap
	if (!isPaused || curCtrlState != 7 || !wantP2Human) {
		RestoreTeamsIfSwapped();
		if (!isPaused) {
			// Detect which player pressed START right before pause activates
#if PPSSPP_PLATFORM(SWITCH)
			if (wantP2Human && curCtrlState == 7 && g_activeP2) {
				u32 p1b = 0, p2b = 0; u8 dummyX = 128, dummyY = 128;
				if (g_activeP1) ReadSwitchPadToPSP(*g_activeP1, p1b, dummyX, dummyY);
				ReadSwitchPadToPSP(*g_activeP2, p2b, dummyX, dummyY);
				if ((p2b & CTRL_START) && !(p1b & CTRL_START)) {
					g_pauseOwner = 1;
				} else if (p1b & CTRL_START) {
					g_pauseOwner = 0;
				}
			} else {
				g_pauseOwner = 0;
			}
#else
			g_pauseOwner = 0;
#endif
		}
	} else if (g_pauseOwner == 1 && !g_teamsSwappedForPause) {
		// Battle is frozen in Pause Menu opened by P2: swap team_head_table[0] <-> [1]
		// so Move List displays Hero 2's moveset cleanly, then restore instantly on unpause!
		u32 base = GetTeamTableBase();
		if (base && Memory::IsValidAddress(base + 4)) {
			u32 s0 = Memory::Read_U32(base + 0);
			u32 s1 = Memory::Read_U32(base + 4);
			if (s0 >= 0x08800000u && s0 < 0x0c000000u && s1 >= 0x08800000u && s1 < 0x0c000000u && s0 != s1) {
				g_savedTeam0 = s0;
				g_savedTeam1 = s1;
				Memory::Write_U32(s1, base + 0);
				Memory::Write_U32(s0, base + 4);
				g_teamsSwappedForPause = true;
			}
		}
	}

	// 4. Toggle P2 Human vs CPU strictly when BOTH 2P Mode is active AND Player 2 controller is connected.
	if (wantP2Human) {
		if (Memory::IsValidAddress(ADDR_F0C_LW) && Memory::Read_U32(ADDR_F04_SW) == INSN_SW_A1_04) {
			Memory::Write_U32(INSN_LW_A1_0C, ADDR_F04_SW);
			Memory::Write_U32(INSN_SW_A1_04, ADDR_F0C_LW);
			currentMIPS->InvalidateICache(ADDR_F04_SW, 8);
		}
		if (Memory::IsValidAddress(ADDR_CTRL_TYPE_P2) && Memory::Read_U32(ADDR_CTRL_TYPE_P2) >= 2) {
			u32 ct0 = Memory::IsValidAddress(ADDR_CTRL_TYPE_P1) ? Memory::Read_U32(ADDR_CTRL_TYPE_P1) : 0;
			Memory::Write_U32(ct0 < 2 ? ct0 : 0, ADDR_CTRL_TYPE_P2);
		}
		if (!g_teamsSwappedForPause && curCtrlState == 7) {
			u32 f1 = GetFighterPtr(1);
			if (f1) {
				Memory::Write_U32(1, f1 + 0x0004);
				Memory::Write_U32(1, f1 + 0x0008);
				Memory::Write_U32(0, f1 + 0x1f2c);
			}
		}
	} else {
		if (Memory::IsValidAddress(ADDR_F0C_LW) && Memory::Read_U32(ADDR_F04_SW) == INSN_LW_A1_0C) {
			Memory::Write_U32(INSN_SW_A1_04, ADDR_F04_SW);
			Memory::Write_U32(INSN_LW_A1_0C, ADDR_F0C_LW);
			currentMIPS->InvalidateICache(ADDR_F04_SW, 8);
		}
	}

	// 5. Fast one-shot RAM scans for ctrl/0000.seq and 2d/chrsel/0000.seq in state 5 (zero per-frame lag!)
	g_frameCounter++;
	if (!g_ctrlSeqPatched && (g_frameCounter % 60) == 1) {
		PatchCtrlSeqInRAM();
	}
	if (wantP2Human && curCtrlState == 5) {
		const bool needFirstScan = (g_chrselCopyCount == 0 && (g_chrselLastScanFrame == 0 || (g_frameCounter - g_chrselLastScanFrame) >= 30));
		const bool needSecondCheck = (g_chrselCopyCount == 1 && g_chrselScansAfterFound == 0 && (g_frameCounter - g_chrselLastScanFrame) >= 60);
		if (needFirstScan || needSecondCheck) {
			if (g_chrselCopyCount >= 1) g_chrselScansAfterFound++;
			g_chrselLastScanFrame = g_frameCounter;
			PatchChrselSeqInRAM();
		}
	} else if (curCtrlState != 5) {
		g_chrselCopyCount = 0;
		g_chrselScansAfterFound = 0;
		g_chrselLastScanFrame = 0;
	}
}

#if PPSSPP_PLATFORM(SWITCH)
inline void WriteSwitchPadCtrlData(u32 dstPtr, u32 count, const PadState *pad, bool negative = false) {
	u32 buttons = 0;
	u8 lx = 128, ly = 128;
	if (pad) {
		ReadSwitchPadToPSP(*pad, buttons, lx, ly);
	}
	if (negative) {
		buttons = ~buttons;
	}
	u32 ts = static_cast<u32>(CoreTiming::GetGlobalTimeUs());
	for (u32 i = 0; i < count; ++i) {
		u32 ptr = dstPtr + i * 16;
		if (!Memory::IsValidAddress(ptr + 15)) break;
		Memory::Write_U32(ts, ptr + 0);
		Memory::Write_U32(buttons, ptr + 4);
		Memory::Write_U8(lx, ptr + 8);
		Memory::Write_U8(ly, ptr + 9);
		Memory::Write_U8(0, ptr + 10);
		Memory::Write_U8(0, ptr + 11);
	}
}
#endif

inline bool HandleCtrlRead(u32 ctrlDataPtr, u32 nBufs, bool negative = false, bool peek = false) {
	if (!IsTargetGame() || nBufs == 0) return false;

	const bool p2Connected = UpdateAndCheckPlayer2();
	TickPatches(p2Connected);

#if PPSSPP_PLATFORM(SWITCH)
	// Always populate ALL 5 samples (0x50 bytes) of raw_ctrl_buf[1] (0x08a782d4) with Player 2 state every frame!
	if (Memory::IsValidAddress(ADDR_RAW_CTRL_P2 + 0x4f)) {
		WriteSwitchPadCtrlData(ADDR_RAW_CTRL_P2, 5, p2Connected ? g_activeP2 : nullptr, false);
	}

	if (ctrlDataPtr == ADDR_RAW_CTRL_P2) {
		WriteSwitchPadCtrlData(ctrlDataPtr, nBufs, p2Connected ? g_activeP2 : nullptr, negative);
		return true;
	}

	if (g_activeP1) {
		const PadState *effectivePad = g_activeP1;
		const u32 curCtrlState = Memory::Read_U32(ADDR_CTRL_STATE);

		// (A) 2P Character Select (state 5): check ALL patched copies of 2d/chrsel/0000.seq for P2's turn (2 or 3)
		if (p2Connected && g_is2PMode && g_activeP2 && curCtrlState == 5) {
			for (int k = 0; k < g_chrselCopyCount; ++k) {
				u32 turnAddr = g_chrselTurnAddrs[k];
				if (turnAddr && Memory::IsValidAddress(turnAddr)) {
					u32 turn = Memory::Read_U32(turnAddr);
					if (turn == 2 || turn == 3) {
						effectivePad = g_activeP2;
						break;
					}
				}
			}
		}

		// (B) In-game Pause Menu (state 7 + pause bit 0x2000): if P2 opened Pause Menu, hand off menu control to Controller 2!
		if (p2Connected && g_is2PMode && g_activeP2 && curCtrlState == 7 && IsBattlePaused() && g_pauseOwner == 1) {
			effectivePad = g_activeP2;
		}

		WriteSwitchPadCtrlData(ctrlDataPtr, nBufs, effectivePad, negative);
		return true;
	}
#endif

	return false;
}

inline void PostHandleCtrlReadP1(u32 ctrlDataPtr, u32 nBufs) {
#if PPSSPP_PLATFORM(SWITCH)
	if (!IsTargetGame() || ctrlDataPtr == ADDR_RAW_CTRL_P2 || nBufs == 0 || !g_activeP1) return;
	const u32 style = padGetStyleSet(g_activeP1);
	if (style & (HidNpadStyleTag_NpadJoyLeft | HidNpadStyleTag_NpadJoyRight)) {
		const u64 b = padGetButtons(g_activeP1);
		if (b & (HidNpadButton_StickL | HidNpadButton_StickR)) {
			for (u32 i = 0; i < nBufs; ++i) {
				u32 ptr = ctrlDataPtr + i * 16;
				if (!Memory::IsValidAddress(ptr + 7)) break;
				u32 cur = Memory::Read_U32(ptr + 4);
				Memory::Write_U32(cur | CTRL_SELECT, ptr + 4);
			}
		}
	}
#endif
}

} // namespace KamenRider2P
