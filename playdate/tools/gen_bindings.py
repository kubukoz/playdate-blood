#!/usr/bin/env python3
"""Generates the Playdate bindings from the SDK's C headers.

    gen_bindings.py [--check] [SDK]

Writes src/api.blood (what games call), c/api.h (C prototypes) and c/api.c (the shims).
Every function in the SDK's tables must be generated, covered by c/extra.c, or omitted with a
reason. Anything else is an error, so a new SDK can't add functions unnoticed.

Each binding has one Blood signature, and its C prototype is derived from that. The C compiler
then checks both the generated shims and the ones written by hand against it.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---- Names -------------------------------------------------------------------

# table struct -> (Blood service, C path from `pd`)
TABLES = {
    "playdate_sys": ("System", "system"),
    "playdate_file": ("Files", "file"),
    "playdate_graphics": ("Graphics", "graphics"),
    "playdate_video": ("Videos", "graphics->video"),
    "playdate_videostream": ("VideoStreams", "graphics->videostream"),
    "playdate_tilemap": ("TileMaps", "graphics->tilemap"),
    "playdate_sprite": ("Sprites", "sprite"),
    "playdate_display": ("Display", "display"),
    "playdate_sound": ("Sound", "sound"),
    "playdate_sound_source": ("Sources", "sound->source"),
    "playdate_sound_fileplayer": ("FilePlayers", "sound->fileplayer"),
    "playdate_sound_sample": ("Samples", "sound->sample"),
    "playdate_sound_sampleplayer": ("SamplePlayers", "sound->sampleplayer"),
    "playdate_sound_signal": ("Signals", "sound->signal"),
    "playdate_sound_lfo": ("Lfos", "sound->lfo"),
    "playdate_sound_envelope": ("Envelopes", "sound->envelope"),
    "playdate_sound_synth": ("Synths", "sound->synth"),
    "playdate_control_signal": ("ControlSignals", "sound->controlsignal"),
    "playdate_sound_instrument": ("Instruments", "sound->instrument"),
    "playdate_sound_track": ("Tracks", "sound->track"),
    "playdate_sound_sequence": ("Sequences", "sound->sequence"),
    "playdate_sound_effect": ("Effects", "sound->effect"),
    "playdate_sound_effect_twopolefilter": ("TwoPoleFilters", "sound->effect->twopolefilter"),
    "playdate_sound_effect_onepolefilter": ("OnePoleFilters", "sound->effect->onepolefilter"),
    "playdate_sound_effect_bitcrusher": ("BitCrushers", "sound->effect->bitcrusher"),
    "playdate_sound_effect_ringmodulator": ("RingModulators", "sound->effect->ringmodulator"),
    "playdate_sound_effect_delayline": ("DelayLines", "sound->effect->delayline"),
    "playdate_sound_effect_overdrive": ("Overdrives", "sound->effect->overdrive"),
    "playdate_sound_channel": ("Channels", "sound->channel"),
    "playdate_json": ("Json", "json"),
    "playdate_lua": ("Lua", "lua"),
    "playdate_scoreboards": ("Scoreboards", "scoreboards"),
    "playdate_network": ("Network", "network"),
    "playdate_http": ("Http", "network->http"),
    "playdate_tcp": ("Tcp", "network->tcp"),
}

# C type -> (Blood handle, what it is)
HANDLES = {
    "LCDBitmap": ("Bitmap", "An image."),
    "LCDBitmapTable": ("BitmapTable", "A numbered set of images."),
    "LCDFont": ("Font", "A font."),
    "LCDFontPage": ("FontPage", "256 consecutive glyphs of a font."),
    "LCDFontGlyph": ("FontGlyph", "One character's shape."),
    "LCDTileMap": ("TileMap", "A grid of images from a `BitmapTable`."),
    "LCDVideoPlayer": ("VideoPlayer", "Plays a `.pdv` file."),
    "LCDStreamPlayer": ("StreamPlayer", "Plays video and audio as it arrives."),
    "SDFile": ("File", "An open file."),
    "PDMenuItem": ("MenuItem", "An item in the system menu."),
    "LCDSprite": ("Sprite", "Something the sprite system moves, draws and collides."),
    "SoundSource": ("SoundSource", "Anything that makes sound."),
    "FilePlayer": ("FilePlayer", "Streams audio from a file."),
    "AudioSample": ("Sample", "Audio held in memory."),
    "SamplePlayer": ("SamplePlayer", "Plays a `Sample`."),
    "PDSynthSignalValue": ("SignalValue", "Anything that can drive a modulator."),
    "PDSynthSignal": ("Signal", "A signal computed by callbacks."),
    "PDSynthLFO": ("Lfo", "A low-frequency oscillator."),
    "PDSynthEnvelope": ("Envelope", "An attack, decay, sustain and release curve."),
    "PDSynth": ("Synth", "A synthesizer voice."),
    "ControlSignal": ("ControlSignal", "A signal with values on a timeline."),
    "PDSynthInstrument": ("Instrument", "A bank of synths."),
    "SequenceTrack": ("Track", "Notes for one instrument."),
    "SoundSequence": ("Sequence", "Tracks that play together."),
    "SoundEffect": ("Effect", "Processes a channel's sound."),
    "TwoPoleFilter": ("TwoPoleFilter", "A two-pole IIR filter."),
    "OnePoleFilter": ("OnePoleFilter", "A one-pole filter."),
    "BitCrusher": ("BitCrusher", "Lowers the resolution of sound."),
    "RingModulator": ("RingModulator", "Multiplies sound by a sine wave."),
    "DelayLine": ("DelayLine", "An echo buffer."),
    "DelayLineTap": ("DelayLineTap", "A point where a `DelayLine` is heard."),
    "Overdrive": ("Overdrive", "Distorts sound."),
    "SoundChannel": ("Channel", "Mixes sources through effects."),
    "LuaUDObject": ("LuaObject", "An object owned by Lua."),
    "HTTPConnection": ("HttpConnection", "An HTTP connection."),
    "TCPConnection": ("TcpConnection", "A TCP connection."),
}
# Handles that exist only on our side of the C code.
OWN_HANDLES = {"JsonEncoder": "Writes JSON through a callback."}

# "extends" in the SDK's comments: handle -> [(method, wider handle)]
WIDEN = {
    "FilePlayer": [("source", "SoundSource")], "SamplePlayer": [("source", "SoundSource")],
    "Synth": [("source", "SoundSource")], "DelayLineTap": [("source", "SoundSource")],
    "Signal": [("value", "SignalValue")], "Lfo": [("value", "SignalValue")],
    "Envelope": [("value", "SignalValue")], "ControlSignal": [("value", "SignalValue")],
    "TwoPoleFilter": [("effect", "Effect")], "OnePoleFilter": [("effect", "Effect")],
    "BitCrusher": [("effect", "Effect")], "RingModulator": [("effect", "Effect")],
    "DelayLine": [("effect", "Effect")], "Overdrive": [("effect", "Effect")],
}

# C enum -> (Blood enum, {C constant: variant}). Values must count up from 0; C checks it.
ENUMS = {
    "PDLanguage": ("Language", "kPDLanguageEnglish=English kPDLanguageJapanese=Japanese kPDLanguageSystem=System"),
    "accessReply": ("AccessReply", "kAccessAsk=Ask kAccessDeny=Deny kAccessAllow=Allow"),
    "LCDBitmapDrawMode": ("DrawMode", "kDrawModeCopy=Copy kDrawModeWhiteTransparent=WhiteTransparent kDrawModeBlackTransparent=BlackTransparent kDrawModeFillWhite=FillWhite kDrawModeFillBlack=FillBlack kDrawModeXOR=Xor kDrawModeNXOR=Nxor kDrawModeInverted=Inverted"),
    "LCDBitmapFlip": ("Flip", "kBitmapUnflipped=None kBitmapFlippedX=X kBitmapFlippedY=Y kBitmapFlippedXY=XY"),
    "LCDSolidColor": ("SolidColor", "kColorBlack=Black kColorWhite=White kColorClear=Clear kColorXOR=Xor"),
    "LCDLineCapStyle": ("LineCap", "kLineCapStyleButt=Butt kLineCapStyleSquare=Square kLineCapStyleRound=Round"),
    "LCDFontLanguage": ("FontLanguage", "kLCDFontLanguageEnglish=English kLCDFontLanguageJapanese=Japanese kLCDFontLanguageUnknown=Unknown"),
    "PDStringEncoding": ("Encoding", "kASCIIEncoding=Ascii kUTF8Encoding=Utf8 k16BitLEEncoding=Utf16Le"),
    "LCDPolygonFillRule": ("FillRule", "kPolygonFillNonZero=NonZero kPolygonFillEvenOdd=EvenOdd"),
    "PDTextWrappingMode": ("Wrap", "kWrapClip=Clip kWrapCharacter=Character kWrapWord=Word"),
    "PDTextAlignment": ("Align", "kAlignTextLeft=Left kAlignTextCenter=Center kAlignTextRight=Right"),
    "SpriteCollisionResponseType": ("CollisionResponse", "kCollisionTypeSlide=Slide kCollisionTypeFreeze=Freeze kCollisionTypeOverlap=Overlap kCollisionTypeBounce=Bounce"),
    "json_value_type": ("JsonKind", "kJSONNull=Null kJSONTrue=True kJSONFalse=False kJSONInteger=Integer kJSONFloat=Float kJSONString=String kJSONArray=Array kJSONTable=Table"),
    "l_valtype": (None, "kInt= kFloat= kStr="),
    "LuaType": ("LuaKind", "kTypeNil=Nil kTypeBool=Bool kTypeInt=Int kTypeFloat=Float kTypeString=String kTypeTable=Table kTypeFunction=Function kTypeThread=Thread kTypeObject=Object"),
    "SoundFormat": ("SoundFormat", "kSound8bitMono=Mono8 kSound8bitStereo=Stereo8 kSound16bitMono=Mono16 kSound16bitStereo=Stereo16 kSoundADPCMMono=MonoAdpcm kSoundADPCMStereo=StereoAdpcm"),
    "LFOType": ("LfoType", "kLFOTypeSquare=Square kLFOTypeTriangle=Triangle kLFOTypeSine=Sine kLFOTypeSampleAndHold=SampleAndHold kLFOTypeSawtoothUp=SawtoothUp kLFOTypeSawtoothDown=SawtoothDown kLFOTypeArpeggiator=Arpeggiator kLFOTypeFunction=Function"),
    "SoundWaveform": ("Waveform", "kWaveformSquare=Square kWaveformTriangle=Triangle kWaveformSine=Sine kWaveformNoise=Noise kWaveformSawtooth=Sawtooth kWaveformPOPhase=PoPhase kWaveformPODigital=PoDigital kWaveformPOVosim=PoVosim"),
    "TwoPoleFilterType": ("FilterType", "kFilterTypeLowPass=LowPass kFilterTypeHighPass=HighPass kFilterTypeBandPass=BandPass kFilterTypeNotch=Notch kFilterTypePEQ=Peq kFilterTypeLowShelf=LowShelf kFilterTypeHighShelf=HighShelf"),
    "MicSource": ("MicSource", "kMicInputAutodetect=Autodetect kMicInputInternal=Internal kMicInputHeadset=Headset"),
    "WifiStatus": ("WifiStatus", "kWifiNotConnected=NotConnected kWifiConnected=Connected kWifiNotAvailable=NotAvailable"),
    "PDSystemEvent": ("Event", "kEventInit=Init kEventInitLua=InitLua kEventLock=Lock kEventUnlock=Unlock kEventPause=Pause kEventResume=Resume kEventTerminate=Terminate kEventKeyPressed=KeyPressed kEventKeyReleased=KeyReleased kEventLowPower=LowPower kEventMirrorStarted=MirrorStarted kEventMirrorEnded=MirrorEnded"),
    # From <stdio.h>, not the SDK.
    "whence": ("Whence", "SEEK_SET=Start SEEK_CUR=Current SEEK_END=End"),
}

# Bit sets and error codes: C type -> (Blood struct, field type, {C constant: Blood constant})
CODES = {
    "PDButtons": ("Buttons", "u32", "kButtonLeft=LEFT kButtonRight=RIGHT kButtonUp=UP kButtonDown=DOWN kButtonB=B kButtonA=A"),
    "PDPeripherals": ("Peripherals", "u32", "kNone=NO_PERIPHERALS kAccelerometer=ACCELEROMETER kAllPeripherals=ALL_PERIPHERALS"),
    "PDPowerStatus": ("PowerStatus", "u32", "kPDPowerStatusCharging=CHARGING kPDPowerStatusUsb=USB_POWER kPDPowerStatusScrews=SCREW_POWER"),
    "FileOptions": ("FileMode", "u32", "kFileRead=READ kFileReadData=READ_DATA kFileWrite=WRITE kFileAppend=APPEND"),
    "PDNetErr": ("NetError", "i32", "NET_OK=NET_OK NET_NO_DEVICE=NET_NO_DEVICE NET_BUSY=NET_BUSY NET_WRITE_ERROR=NET_WRITE_ERROR NET_WRITE_BUSY=NET_WRITE_BUSY NET_WRITE_TIMEOUT=NET_WRITE_TIMEOUT NET_READ_ERROR=NET_READ_ERROR NET_READ_BUSY=NET_READ_BUSY NET_READ_TIMEOUT=NET_READ_TIMEOUT NET_READ_OVERFLOW=NET_READ_OVERFLOW NET_FRAME_ERROR=NET_FRAME_ERROR NET_BAD_RESPONSE=NET_BAD_RESPONSE NET_ERROR_RESPONSE=NET_ERROR_RESPONSE NET_RESET_TIMEOUT=NET_RESET_TIMEOUT NET_BUFFER_TOO_SMALL=NET_BUFFER_TOO_SMALL NET_UNEXPECTED_RESPONSE=NET_UNEXPECTED_RESPONSE NET_NOT_CONNECTED_TO_AP=NET_NOT_CONNECTED_TO_AP NET_NOT_IMPLEMENTED=NET_NOT_IMPLEMENTED NET_CONNECTION_CLOSED=NET_CONNECTION_CLOSED"),
}
# What the tests found out, for functions whose own docs don't say.
ONE_REQUEST = "Make a new connection for each request: a second one on the same connection crashes\n    /// Playdate OS 3.1.2, plain C or not."
OLD_CRUSHER = "Deprecated: use `set_depth` and `set_downsampling`, which are easier to control."
NOTES = {
    "playdate_sound_effect_bitcrusher.setAmount": OLD_CRUSHER,
    "playdate_sound_effect_bitcrusher.setAmountModulator": OLD_CRUSHER,
    "playdate_sound_effect_bitcrusher.setUndersampling": OLD_CRUSHER,
    "playdate_sound_effect_bitcrusher.setUndersampleModulator": OLD_CRUSHER,
    "playdate_sys.exitToLauncher": "The game gets `Event.Terminate` first.",
    "playdate_sound.requestMicAccess": "Ask before `set_mic_callback`. The callback is for an answer of `Ask`.",
    "playdate_http.get": ONE_REQUEST,
    "playdate_http.post": ONE_REQUEST,
    "playdate_http.query": ONE_REQUEST,
    "playdate_tcp.write": "Careful: on Playdate OS 3.1.2, frequent writes can stop anything more from arriving, with no\n"
        "    /// error and the connection still open. Writing only in a frame that just received something\n"
        "    /// makes it rarer, not impossible. See the README.",
}
CODE_DOCS = {
    "Buttons": "A set of buttons.",
    "Peripherals": "A set of sensors.",
    "PowerStatus": "Where the console's power comes from, and whether it's charging.",
    "FileMode": "How to open a file.",
    "NetError": "`NET_OK`, or what went wrong on the network.",
}

# Records with the same layout in C and Blood: C type -> (Blood struct, doc, fields)
RECORDS = {
    "PDRect": ("Rect", "A rectangle.", "x:f32 y:f32 width:f32 height:f32"),
    "LCDRect": ("Edges", "A rectangle in pixels, by its edges. `right` and `bottom` are just outside it.", "left:i32 right:i32 top:i32 bottom:i32"),
    "FileStat": ("FileStat", "What `Files.stat` finds.", "is_dir:i32 size:u32 year:i32 month:i32 day:i32 hour:i32 minute:i32 second:i32"),
    "PDDateTime": ("DateTime", "A date and time. `weekday` runs from 1, Monday, to 7.", "year:u16 month:u8 day:u8 weekday:u8 hour:u8 minute:u8 second:u8"),
}
# Records c/extra.c fills in field by field.
OWN_RECORDS = {
    "Collision": ("One thing a sprite ran into.", "sprite:Sprite other:Sprite response:CollisionResponse overlaps:bool time:f32 move_x:f32 move_y:f32 normal_x:i32 normal_y:i32 touch_x:f32 touch_y:f32 sprite_rect:Rect other_rect:Rect"),
    "LineHit": ("Where a line crosses a sprite. `enter` and `exit` run from 0 to 1 along it.", "sprite:Sprite enter:f32 exit:f32 enter_x:f32 enter_y:f32 exit_x:f32 exit_y:f32"),
    "BitmapInfo": ("The size of a bitmap, and where its bytes are. `mask` is 0 without one.", "width:i32 height:i32 row_bytes:i32 has_mask:bool"),
    "SampleInfo": ("What a `Sample` holds.", "format:SoundFormat sample_rate:u32 bytes:u32"),
    "SystemInfo": ("The console's software.", "os_version:u32 language:Language pdx_version:u32"),
    "Score": ("One line of a scoreboard.", "rank:u32 value:u32"),
    "ScoresInfo": ("What came with a list of scores.", "count:u32 last_updated:u32 player_included:bool limit:u32"),
    "JsonResult": ("What decoding ended with.", "kind:JsonKind integer:i32 number:f32"),
}

M = "std.ffi.MutPtr<%s>"
def data(handle): return M % (handle + "Data")
CTX = "u32"
# C callback type -> Blood function type. Pointer arguments must be bare `MutPtr`s: Blood passes
# a wrapper struct as 64 bits even where pointers have 32. Two PDRects arrive as eight floats,
# which is the same thing to both ARM calling conventions.
CALLBACKS = {
    "PDMenuItemCallbackFunction": f"fn({CTX}) -> ()",
    "PDButtonCallbackFunction": f"fn(Buttons, i32, u32, {CTX}) -> i32",
    "AccessRequestCallback": f"fn(bool, {CTX}) -> ()",
    "LCDSpriteDrawFunction": f"fn({data('Sprite')}, f32, f32, f32, f32, f32, f32, f32, f32) -> ()",
    "LCDSpriteUpdateFunction": f"fn({data('Sprite')}) -> ()",
    "LCDSpriteCollisionFilterProc": f"fn({data('Sprite')}, {data('Sprite')}) -> CollisionResponse",
    "sndCallbackProc": f"fn({data('SoundSource')}, {CTX}) -> ()",
    "signalStepFunc": f"fn({CTX}, {M % 'i32'}, {M % 'f32'}) -> f32",
    "signalNoteOnFunc": f"fn({CTX}, f32, f32, f32) -> ()",
    "signalNoteOffFunc": f"fn({CTX}, i32, i32) -> ()",
    "signalDeallocFunc": f"fn({CTX}) -> ()",
    "synthRenderFunc": f"fn({CTX}, {M % 'i32'}, Option<{M % 'i32'}>, i32, u32, i32) -> i32",
    "synthNoteOnFunc": f"fn({CTX}, f32, f32, f32) -> ()",
    "synthReleaseFunc": f"fn({CTX}, i32) -> ()",
    "synthSetParameterFunc": f"fn({CTX}, i32, f32) -> i32",
    "synthDeallocFunc": f"fn({CTX}) -> ()",
    "synthCopyUserdata": f"fn({CTX}) -> {CTX}",
    "SequenceFinishedCallback": f"fn({data('Sequence')}, {CTX}) -> ()",
    "effectProc": f"fn({data('Effect')}, {M % 'i32'}, {M % 'i32'}, i32, i32) -> i32",
    "AudioSourceFunction": f"fn({CTX}, {M % 'i16'}, {M % 'i16'}, i32) -> i32",
    "RecordCallback": f"fn({CTX}, {M % 'i16'}, i32) -> i32",
    "HTTPConnectionCallback": f"fn({data('HttpConnection')}) -> ()",
    # Blood traps on a NULL where the type doesn't allow one, and on a reused connection the SDK passes some.
    "HTTPHeaderCallback": f"fn({data('HttpConnection')}, Option<std.ffi.CStr>, Option<std.ffi.CStr>) -> ()",
    "TCPConnectionCallback": f"fn({data('TcpConnection')}, NetError) -> ()",
    "TCPOpenCallback": f"fn({data('TcpConnection')}, NetError, {CTX}) -> ()",
    "lua_CFunction": f"fn({M % 'LuaState'}) -> i32",
}
# Function pointers the SDK spells out in place: "table.function.parameter" -> Blood type.
INLINE_CALLBACKS = {
    "playdate_sys.setSerialMessageCallback.callback": "fn(std.ffi.CStr) -> ()",
    "playdate_sys.getServerTime.callback": "fn(Option<std.ffi.CStr>, Option<std.ffi.CStr>) -> ()",
    "playdate_file.listfiles.callback": f"fn(std.ffi.CStr, {CTX}) -> ()",
    "playdate_sound_fileplayer.setMP3StreamSource.dataSource": f"fn({M % 'u8'}, i32, {CTX}) -> i32",
    "playdate_sound_lfo.setFunction.lfoFunc": f"fn({data('Lfo')}, {CTX}) -> f32",
    "playdate_sound.getHeadphoneState.changeCallback": "fn(i32, i32) -> ()",
    "playdate_network.setEnabled.callback": "fn(NetError) -> ()",
}

# These name a function, not a pointer to one, but the SDK passes them without a star.
FUNCTION_TYPES = {"sndCallbackProc", "TCPOpenCallback"}

BOOL_PARAMS = {
    "flag", "disable", "showhidden", "recursive", "stereo", "interpolate", "tile", "global",
    "mute", "playNotes", "create", "keepalive", "usessl", "headphone", "speaker",
}
BOOL_PARAMS_AT = {
    "playdate_lua.pushBool.val", "playdate_display.setFlipped.x", "playdate_display.setFlipped.y",
    "playdate_sound_effect_delayline.setTapChannelsFlipped.flip",
}
BOOL_RETURNS = re.compile(
    r"^(is[A-Z]|did[A-Z]|should|updatesEnabled|collisionsEnabled|getFlipped|getReduceFlashing"
    r"|setCrankSoundsDisabled|load|decompress|setContext|renderFrame|setBitmapMask|checkMask"
    r"|addSource$|removeSource|addEffect|removeEffect|addChannel|removeChannel|addVoice"
    r"|setMicCallback|setWavetable|setParameter$|play$|getNoteAtIndex|argIsNil|getArgBool"
    r"|indexMetatable|addFunction|callFunction$)")

RENAME = {
    "playdate_sys.getCurrentTimeMilliseconds": "milliseconds",
    "playdate_sys.shouldDisplay24HourTime": "uses_24_hour_time",
    "playdate_file.listfiles": "list",
    "playdate_file.geterr": "error",
    "playdate_sprite.addSprite": "add",
    "playdate_sprite.removeSprite": "remove",
    "playdate_sprite.removeAllSprites": "remove_all",
    "playdate_sprite.getSpriteCount": "count",
    "playdate_sprite.drawSprites": "draw",
    "playdate_sprite.updateAndDrawSprites": "update_and_draw",
    "playdate_sound_sample.newSampleBuffer": "new_buffer",
    "playdate_sound_signal.newSignalForValue": "for_value",
    "playdate_sound.getCurrentTime": "time",
    "playdate_lua.getBitmap": "arg_bitmap",
    "playdate_lua.getSprite": "arg_sprite",
    "playdate_sound_sequence.loadMIDIFile": "load_midi",
    "playdate_tcp.getError": "error",
    "playdate_graphics.getFrame": "frame_ptr",
    "playdate_graphics.getDisplayFrame": "display_frame_ptr",
}

DEPRECATED = "deprecated by the SDK; its replacement is bound"
OMIT = {
    "playdate_sys.setUpdateCallback": "c/runtime.c owns it and calls the game's `pd_game_update`",
    "playdate_sys.formatString": "a C printf; Blood has string interpolation",
    "playdate_sys.vaFormatString": "a C printf; Blood has string interpolation",
    "playdate_sys.parseString": "a C scanf; Blood has `std.num.parse_*`",
    "playdate_graphics.setStencil": DEPRECATED,
    "playdate_graphics.makeFontFromData_deprecated": DEPRECATED,
    "playdate_sprite.setStencil": DEPRECATED,
    "playdate_sound_synth.setGenerator_deprecated": DEPRECATED,
    "playdate_sound_sequence.getTempo_deprecated": DEPRECATED,
    "playdate_lua.callFunction_deprecated": DEPRECATED,
}

# Written by hand in c/extra.c: service -> [(SDK functions covered, doc, Blood signature)]
J = M % "JsonDecoder"
HAND = {
    "System": [
        ("realloc", "Playdate's allocator: `ptr` 0 allocates, `size` 0 frees.", "realloc(ptr: u64, size: u32) -> u64"),
        ("logToConsole", "Writes a line to the console.", "log(message: [u8])"),
        ("error", "Shows `message` on the error screen and stops the game.", "error(message: [u8])"),
        ("getSecondsSinceEpoch", "Seconds since midnight UTC on 1 January 2000.", "seconds_since_epoch(mut milliseconds: u32) -> u32"),
        ("addOptionsMenuItem", "`options` has one option per line.", "add_options_menu_item(title: [u8], options: [u8], callback: PDMenuItemCallbackFunction, context: u32) -> MenuItem"),
        ("getLaunchArgs", "What the game was started with, if anything.", "launch_args() -> Option<str>"),
        ("", "The path the game was started from.", "launch_path() -> Option<str>"),
        ("sendMirrorData", "", "send_mirror_data(command: u8, data: [u8]) -> bool"),
        ("getLocalizedText", "Looks `key` up in the game's `.strings` file for `language`.", "localized_text(key: [u8], language: Language) -> Option<str>"),
        ("getSystemInfo", "", "system_info(mut out: SystemInfo)"),
        ("", "Why the last `load_*` failed.", "load_error() -> Option<str>"),
    ],
    "Graphics": [
        ("drawText", "Draws `text` and returns its width.", "draw_text(text: [u8], encoding: Encoding, x: i32, y: i32) -> i32"),
        ("drawTextInRect", "", "draw_text_in_rect(text: [u8], encoding: Encoding, x: i32, y: i32, width: i32, height: i32, wrap: Wrap, align: Align)"),
        ("getTextWidth", "", "text_width(font: Font, text: [u8], encoding: Encoding, tracking: i32) -> i32"),
        ("getTextHeightForMaxWidth", "", "text_height_for_max_width(font: Font, text: [u8], max_width: i32, encoding: Encoding, wrap: Wrap, tracking: i32, extra_leading: i32) -> i32"),
        ("fillPolygon", "`points` holds x, y pairs.", "fill_polygon(points: [i32], color: Color, rule: FillRule)"),
        ("getBitmapData", "", "bitmap_info(bitmap: Bitmap, mut out: BitmapInfo)"),
        ("", "Copies pixels out, from byte `at`, and returns how many bytes there were.", "read_bitmap(bitmap: Bitmap, at: u32, mut out: [u8]) -> u32"),
        ("", "Copies pixels in, from byte `at`, and returns how many bytes fitted.", "write_bitmap(bitmap: Bitmap, at: u32, data: [u8]) -> u32"),
        ("", "`read_bitmap` for the mask.", "read_bitmap_mask(bitmap: Bitmap, at: u32, mut out: [u8]) -> u32"),
        ("", "`write_bitmap` for the mask.", "write_bitmap_mask(bitmap: Bitmap, at: u32, data: [u8]) -> u32"),
        ("", "Copies bytes out of the frame being drawn: 240 rows of 52.", "read_frame(at: u32, mut out: [u8]) -> u32"),
        ("", "Copies bytes into the frame being drawn. Call `mark_updated_rows` after.", "write_frame(at: u32, data: [u8]) -> u32"),
        ("getPageGlyph", "", "page_glyph(page: FontPage, character: u32, mut bitmap: Bitmap, mut advance: i32) -> FontGlyph"),
        ("getFontGlyph", "`page_glyph` without the page.", "font_glyph(font: Font, character: u32, mut bitmap: Bitmap, mut advance: i32) -> FontGlyph"),
        ("makeFontFromData", "Copies `data`, which has to outlive the font, and never frees it.", "make_font_from_data(data: [u8], wide: bool) -> Font"),
        ("getDebugBitmap", "Shown over the screen in the Simulator. There is none on the device.", "debug_bitmap() -> Bitmap"),
        ("", "Stores an 8 by 8 pattern: 8 rows of pixels, then 8 rows of mask. Use it as `Color.pattern(slot)`; there are 32 slots.", "set_pattern(slot: u32, rows: [u8])"),
        ("setColorToPattern", "`set_pattern` from the 8 by 8 pixels of `bitmap` at `x`, `y`.", "set_pattern_from_bitmap(slot: u32, bitmap: Bitmap, x: i32, y: i32)"),
    ],
    "TileMaps": [
        ("setTiles", "Fills the map with `tiles`, `row_width` to a row.", "set_tiles(map: TileMap, tiles: [u16], row_width: i32)"),
    ],
    "Sprites": [
        ("removeSprites", "", "remove_many(sprites: [Sprite])"),
        ("setStencilPattern", "`rows` is 8 bytes.", "set_stencil_pattern(sprite: Sprite, rows: [u8])"),
        ("checkCollisions", "Like `move_with_collisions`, without moving.", "check_collisions(sprite: Sprite, goal_x: f32, goal_y: f32, mut actual_x: f32, mut actual_y: f32, mut out: [Collision]) -> u32"),
        ("moveWithCollisions", "Moves towards the goal. Returns how many collisions there were; `out` gets as many as fit.", "move_with_collisions(sprite: Sprite, goal_x: f32, goal_y: f32, mut actual_x: f32, mut actual_y: f32, mut out: [Collision]) -> u32"),
        ("querySpritesAtPoint", "Returns how many there were, like every query here; `out` gets as many as fit.", "at_point(x: f32, y: f32, mut out: [Sprite]) -> u32"),
        ("querySpritesInRect", "", "in_rect(x: f32, y: f32, width: f32, height: f32, mut out: [Sprite]) -> u32"),
        ("querySpritesAlongLine", "", "along_line(x1: f32, y1: f32, x2: f32, y2: f32, mut out: [Sprite]) -> u32"),
        ("querySpriteInfoAlongLine", "", "hits_along_line(x1: f32, y1: f32, x2: f32, y2: f32, mut out: [LineHit]) -> u32"),
        ("overlappingSprites", "", "overlapping(sprite: Sprite, mut out: [Sprite]) -> u32"),
        ("allOverlappingSprites", "Overlapping sprites, in pairs.", "all_overlapping(mut out: [Sprite]) -> u32"),
    ],
    "Samples": [
        ("newSampleFromData", "Copies `data`; `free` releases it.", "from_data(data: [u8], format: SoundFormat, sample_rate: u32) -> Sample"),
        ("getData", "", "info(sample: Sample, mut out: SampleInfo)"),
        ("", "Copies audio out, from byte `at`, and returns how many bytes there were.", "read(sample: Sample, at: u32, mut out: [u8]) -> u32"),
        ("", "Copies audio in, from byte `at`, and returns how many bytes fitted.", "write(sample: Sample, at: u32, data: [u8]) -> u32"),
    ],
    "Lfos": [
        ("setArpeggiation", "`steps` are in half steps. They are copied and never freed.", "set_arpeggiation(lfo: Lfo, steps: [f32])"),
    ],
    "Json": [
        ("decodeString", "Decodes `text`, calling back for each value. Every callback is optional.", "decode_string(text: [u8], handlers: JsonHandlers, context: u32, mut out: JsonResult) -> bool"),
        ("decode", "Decodes what `read` puts in its buffer. It returns the number of bytes, or 0 at the end.", f"decode(read: `fn(u32, {M % 'u8'}, i32) -> i32`, handlers: JsonHandlers, context: u32, mut out: JsonResult) -> bool"),
        ("", "The callbacks for one decoding: errors, then what the SDK calls them.", "set_handlers(handlers: JsonHandlers, "
            f"decode_error: `fn({J}, Option<std.ffi.CStr>, i32) -> ()`, "
            f"will_decode_sublist: `fn({J}, Option<std.ffi.CStr>, JsonKind) -> ()`, "
            f"should_decode_key: `fn({J}, std.ffi.CStr) -> i32`, "
            f"did_decode_key: `fn({J}, std.ffi.CStr, JsonKind, i32, f32, Option<std.ffi.CStr>) -> ()`, "
            f"should_decode_index: `fn({J}, i32) -> i32`, "
            f"did_decode_index: `fn({J}, i32, JsonKind, i32, f32, Option<std.ffi.CStr>) -> ()`, "
            f"did_decode_sublist: `fn({J}, Option<std.ffi.CStr>, JsonKind) -> u32`)"),
        ("", "One of 4 sets of callbacks, emptied.", "handlers(slot: u32) -> JsonHandlers"),
        ("", "Inside a callback: the context given to `decode`.", f"context(decoder: {J}) -> u32"),
        ("", "Inside a callback: where in the document it is.", f"path(decoder: {J}) -> Option<str>"),
        ("", "Inside `will_decode_sublist`: whether to get the sublist as one string.", f"set_return_string(decoder: {J}, flag: bool)"),
        ("initEncoder", "`write` gets each piece of text.", f"new_encoder(write: `fn(u32, {M % 'u8'}, i32) -> ()`, context: u32, pretty: bool) -> JsonEncoder"),
        ("", "", "free_encoder(encoder: JsonEncoder)"),
        ("", "", "start_array(encoder: JsonEncoder)"),
        ("", "Call it before each member.", "add_array_member(encoder: JsonEncoder)"),
        ("", "", "end_array(encoder: JsonEncoder)"),
        ("", "", "start_table(encoder: JsonEncoder)"),
        ("", "Call it before each value.", "add_table_member(encoder: JsonEncoder, name: [u8])"),
        ("", "", "end_table(encoder: JsonEncoder)"),
        ("", "", "write_null(encoder: JsonEncoder)"),
        ("", "", "write_bool(encoder: JsonEncoder, value: bool)"),
        ("", "", "write_int(encoder: JsonEncoder, value: i32)"),
        ("", "", "write_double(encoder: JsonEncoder, value: f64)"),
        ("", "", "write_string(encoder: JsonEncoder, value: [u8])"),
    ],
    "Lua": [
        ("registerClass", "Starts a class. Add to it, then call `class_end`. Classes are never freed.", "class_begin(name: [u8], is_static: bool)"),
        ("", "", "class_function(name: [u8], function: lua_CFunction)"),
        ("", "", "class_int(name: [u8], value: u32)"),
        ("", "", "class_float(name: [u8], value: f32)"),
        ("", "", "class_string(name: [u8], value: [u8])"),
        ("", "Registers the class; see `System.load_error` if it returns false.", "class_end() -> bool"),
        ("getArgType", "", "arg_kind(pos: i32) -> LuaKind"),
        ("", "The class of an object argument.", "arg_class(pos: i32) -> Option<str>"),
        ("getArgBytes", "Copies bytes out and returns how many there were.", "arg_bytes(pos: i32, mut out: [u8]) -> u32"),
        ("getArgObject", "The value given to `push_object`, or 0 if it isn't a `kind`.", "arg_object(pos: i32, kind: [u8], mut object: LuaObject) -> u64"),
        ("pushObject", "`kind` is copied and never freed.", "push_object(value: u64, kind: [u8], values: i32) -> LuaObject"),
        ("pushBytes", "", "push_bytes(data: [u8])"),
    ],
    "Scoreboards": [
        ("getScoreboards", "", f"scoreboards(callback: `fn(Option<{M % 'BoardsData'}>, Option<std.ffi.CStr>) -> ()`) -> i32"),
        ("addScore", "", f"add_score(board: [u8], value: u32, callback: `fn(Option<{M % 'ScoreData'}>, Option<std.ffi.CStr>) -> ()`) -> i32"),
        ("getPersonalBest", "", f"personal_best(board: [u8], callback: `fn(Option<{M % 'ScoreData'}>, Option<std.ffi.CStr>) -> ()`) -> i32"),
        ("getScores", "", f"scores(board: [u8], callback: `fn(Option<{M % 'ScoresData'}>, Option<std.ffi.CStr>) -> ()`) -> i32"),
        ("freeScore", "", f"free_score(score: {M % 'ScoreData'})"),
        ("freeBoardsList", "", f"free_boards(boards: {M % 'BoardsData'})"),
        ("freeScoresList", "", f"free_scores(scores: {M % 'ScoresData'})"),
        ("", "", f"read_score(score: {M % 'ScoreData'}, mut out: Score)"),
        ("", "", f"score_player(score: {M % 'ScoreData'}) -> Option<str>"),
        ("", "", f"score_board(score: {M % 'ScoreData'}) -> Option<str>"),
        ("", "", f"scores_info(scores: {M % 'ScoresData'}, mut out: ScoresInfo)"),
        ("", "", f"scores_board(scores: {M % 'ScoresData'}) -> Option<str>"),
        ("", "Line `index`, which `free_scores` frees.", f"scores_at(scores: {M % 'ScoresData'}, index: u32, mut out: Score)"),
        ("", "", f"scores_player_at(scores: {M % 'ScoresData'}, index: u32) -> Option<str>"),
        ("", "", f"board_count(boards: {M % 'BoardsData'}) -> u32"),
        ("", "", f"boards_last_updated(boards: {M % 'BoardsData'}) -> u32"),
        ("", "", f"board_id(boards: {M % 'BoardsData'}, index: u32) -> Option<str>"),
        ("", "", f"board_name(boards: {M % 'BoardsData'}, index: u32) -> Option<str>"),
    ],
    # Not an SDK table: safe access to the raw memory some callbacks and functions hand out.
    "Memory": [
        ("", "Copies `data` to `to`, from element `at`.", f"write_u8(to: {M % 'u8'}, at: u32, data: [u8])"),
        ("", "One of 64 words that start at 0 and last as long as the game.", "global(slot: u32) -> u64"),
        ("", "", "set_global(slot: u32, value: u64)"),
        ("", "", f"write_i16(to: {M % 'i16'}, at: u32, data: [i16])"),
        ("", "", f"write_i32(to: {M % 'i32'}, at: u32, data: [i32])"),
        ("", "", f"write_f32(to: {M % 'f32'}, at: u32, data: [f32])"),
        ("", "Fills `out` from `from`, from element `at`.", f"read_u8(from: {M % 'u8'}, at: u32, mut out: [u8])"),
        ("", "", f"read_i16(from: {M % 'i16'}, at: u32, mut out: [i16])"),
        ("", "", f"read_i32(from: {M % 'i32'}, at: u32, mut out: [i32])"),
        ("", "", f"read_f32(from: {M % 'f32'}, at: u32, mut out: [f32])"),
    ],
    # Ours too: connections that c/net.c looks after, behind src/net.blood.
    "Net": [
        ("", "", "access(purpose: [u8]) -> u32"),
        ("", "", "request(host: [u8], port: i32, ssl: bool, method: [u8], path: [u8], headers: [u8], body: [u8], mut error: i32) -> u32"),
        ("", "", "connect(host: [u8], port: i32, ssl: bool, mut error: i32) -> u32"),
        ("", "", "poll(id: u32, mut out: [u8], mut value: i32) -> u32"),
        ("", "", "send(id: u32, data: [u8]) -> i32"),
        ("", "", "set_patience(id: u32, ms: u32)"),
        ("", "", "close(id: u32)"),
    ],
}
SERVICE_DOCS = {
    "Net": "What `Request`, `Socket` and `network_access` are made of. Use those.",
    "Memory": "Access to memory that isn't Blood's. Nothing checks the pointers or their bounds.\n/// `global` is how a callback, which gets no game state, can leave word for the next update.",
}
OPAQUE = ["LuaState", "JsonDecoder", "ScoreData", "ScoresData", "BoardsData"]

# ---- Reading the headers -----------------------------------------------------

def split_top(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch in "(<[": depth += 1
        if ch in ")]" or (ch == ">" and not cur.endswith("-")): depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip()); cur = ""
        else:
            cur += ch
    if cur.strip(): out.append(cur.strip())
    return out

def read_headers(sdk):
    d = os.path.join(sdk, "C_API", "pd_api")
    text = open(os.path.join(sdk, "C_API", "pd_api.h"), encoding="utf-8").read()
    for f in sorted(os.listdir(d)):
        text += open(os.path.join(d, f), encoding="utf-8").read()
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)

def parse_param(p):
    m = re.search(r"\(\s*\*\s*(\w+)\s*\)\s*\(", p)
    if m: return ("callback", m.group(1))
    m = re.match(r"^(.*?)(\w*)\s*(\[\d*\])?$", p, re.S)
    ctype, name = m.group(1).strip(), m.group(2)
    if not ctype: ctype, name = name, ""
    if m.group(3): ctype += "*"
    return (re.sub(r"\s*\*", "*", re.sub(r"\b(struct|enum)\s+", "", ctype)).strip(), name)

def parse_tables(text):
    tables = {}
    for m in re.finditer(r"\bstruct (playdate_\w+)\s*\{(.*?)\n\};", text, re.S):
        funcs = []
        for item in m.group(2).split(";"):
            item = " ".join(item.split())
            f = re.match(r"^(.*?)\(\s*\*\s*(\w+)\s*\)\s*\((.*)\)$", item)
            if f:
                params = [] if f.group(3).strip() in ("", "void") else [
                    ("...", "") if p == "..." else parse_param(p) for p in split_top(f.group(3))]
                ret = re.sub(r"\s*\*", "*", re.sub(r"\b(struct|enum)\s+", "", f.group(1))).strip()
                funcs.append((f.group(2), ret, params))
            elif item and not re.match(r"^const struct playdate_\w+ ?\* ?\w+$", item) and "reserved" not in item:
                sys.exit(f"{m.group(1)}: can't read `{item}`")
        tables[m.group(1)] = funcs
    return tables

def parse_enumerators(text):
    names = set()
    for m in re.finditer(r"\benum\s*\w*\s*\{(.*?)\}", text, re.S):
        for item in m.group(1).split(","):
            if item.strip(): names.add(item.split("=")[0].strip())
    return names

# ---- Signatures --------------------------------------------------------------

def pairs(s): return [tuple(x.split("=")) for x in s.split()]
def fields(s): return [tuple(x.split(":")) for x in s.split()]

HANDLE_OF = {c: b for c, (b, _) in HANDLES.items()}
ENUM_OF = {c: b for c, (b, _) in ENUMS.items() if b}
CODE_OF = {c: (b, t) for c, (b, t, _) in CODES.items()}
RECORD_OF = {c: r[0] for c, r in RECORDS.items()}
BLOOD_HANDLES = set(HANDLE_OF.values()) | set(OWN_HANDLES)
BLOOD_RECORDS = set(RECORD_OF.values()) | set(OWN_RECORDS)
SCALARS = {"i32": "int32_t", "u32": "uint32_t", "f32": "float", "f64": "double", "bool": "bool",
           "u8": "uint8_t", "u16": "uint16_t", "i16": "int16_t", "u64": "uint64_t"}

def c_scalar(t):
    if t in SCALARS: return SCALARS[t]
    if t in BLOOD_HANDLES: return "uint64_t"
    if t in ENUM_OF.values() or t in ("Color", "JsonHandlers"): return "uint32_t"
    for b, field in CODE_OF.values():
        if t == b: return SCALARS[field]
    return None

def c_param(access, name, t):
    """The C parameters Blood passes for one parameter."""
    m = re.match(r"^\[(\w+)\]$", t)
    if m:
        const = "" if access == "mut" else "const "
        return f"{const}{c_scalar(m.group(1)) or 'pdb_' + m.group(1)}* {name}, size_t {name}_len"
    if t in BLOOD_RECORDS: return f"{'' if access == 'mut' else 'const '}pdb_{t}* {name}"
    if t.startswith("Option<std.ffi.CFn"): return f"pdb_fn {name}"
    if t.startswith("std.ffi.MutPtr<"): return f"{SCALARS.get(t[15:-1], 'void')}* {name}"
    s = c_scalar(t)
    if s is None: sys.exit(f"no C type for `{t}`")
    return f"{s}{'*' if access == 'mut' else ''} {name}"

def c_return(t):
    if not t: return "void"
    if t == "Option<str>": return "const char*"
    if t.startswith("std.ffi.MutPtr<"): return SCALARS.get(t[15:-1], "void") + "*"
    return c_scalar(t)

def cfn(t): return f"Option<std.ffi.CFn<{t}>>"

def snake(name):
    name = re.sub(r"([a-z\d])([A-Z])", r"\1_\2", name)
    return re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name).lower()

KEYWORDS = {"type": "kind", "loop": "looped", "in": "input", "mod": "modulator", "func": "function",
            "usessl": "use_ssl", "keepalive": "keep_alive", "bgcolor": "color", "idx": "index", "xscale": "x_scale",
            "yscale": "y_scale", "centerx": "center_x", "centery": "center_y", "goalx": "goal_x", "goaly": "goal_y",
            "from": "source", "to": "target", "callback": "callback", "ud": "context", "move": "motion"}
def param_name(name):
    name = re.sub(r"^out(?=[A-Z])", "", name)
    s = snake(name)
    s = re.sub(r"^out(?=[a-z])", "", s) if s not in ("out",) else s
    return KEYWORDS.get(s, s)

def op_name(table, name):
    key = f"{table}.{name}"
    if key in RENAME: return RENAME[key]
    if table != "playdate_graphics":
        m = re.match(r"^(new|free)[A-Z]\w*$", name)
        if m and name != "freeTap": return m.group(1)
    s = snake(name)
    return s[4:] if s.startswith("get_") else s

class Op:
    def __init__(self, service, name, params, ret, doc, body=None):
        self.service, self.name, self.params, self.ret, self.doc, self.body = service, name, params, ret, doc, body
        self.symbol = f"pdb_{snake(service)}_{name}"

    def blood(self):
        ps = ", ".join(f"{'mut ' if a == 'mut' else ''}{n}: {t}" for a, n, t in self.params)
        ret = f" -> {self.ret}" if self.ret else ""
        doc = "".join(f"    /// {line}\n" for line in self.doc)
        return f'{doc}    fn {self.name}({ps}){ret} = "{self.symbol}"\n'

    def prototype(self):
        ps = ", ".join(c_param(a, n, t) for a, n, t in self.params) or "void"
        return f"{c_return(self.ret)} {self.symbol}({ps})"

CONTEXTS = {"userdata", "context", "ud", "buttonud"}

def generate(table, name, ret, params):
    """The Blood signature and C body for one SDK function."""
    service, path = TABLES[table]
    key = f"{table}.{name}"
    out, args, pre = [], [], []
    i = 0
    while i < len(params):
        ctype, pname = params[i]
        n = param_name(pname) if pname else param_name(ctype.rstrip("*").replace("LCD", ""))
        nxt = params[i + 1] if i + 1 < len(params) else ("", "")
        base = ctype.replace("const ", "").rstrip("*").strip()
        stars = ctype.count("*")
        i += 1
        if ctype == "callback":
            out.append(("", n, cfn(INLINE_CALLBACKS[f"{key}.{pname}"])))
            args.append(f"(void*){n}")
        elif base in CALLBACKS:
            out.append(("", n, cfn(CALLBACKS[base])))
            args.append(f"({base}{'*' if stars or base in FUNCTION_TYPES else ''}){n}")
        elif ctype == "const char**":
            pre.append("pdb_load_error = NULL;")
            args.append("&pdb_load_error")
        elif (re.search(r"(len|length)$", nxt[1]) and stars == 1 and pname not in CONTEXTS
              and base in ("void", "char", "uint8_t")):
            mut = "" if "const" in ctype else "mut"
            out.append((mut, n, "[u8]"))
            args += [f"{n}_len ? ({ctype}){n} : NULL", f"({nxt[0]}){n}_len"]
            i += 1
        elif ctype == "const char*":
            out.append(("", n, "[u8]"))
            pre.append(f"PDB_CSTR({n});")
            # Asking for access to any server, or for no stated purpose, is a NULL.
            args.append(f"{n}_len ? {n}_z.s : NULL" if name in ("requestAccess", "requestMicAccess") else f"{n}_z.s")
        elif ctype == "void*" and pname in CONTEXTS:
            out.append(("", "context", "u32"))
            args.append("(void*)(uintptr_t)context")
        elif base in HANDLE_OF and stars == 1:
            out.append(("", n, HANDLE_OF[base]))
            args.append(f"({base}*)(uintptr_t){n}")
        elif base == "LCDColor":
            out.append(("", n, "Color")); args.append(f"pdb_color({n})")
        elif base in ENUM_OF and stars == 0:
            out.append(("", n, ENUM_OF[base])); args.append(f"({base_c(base)}){n}")
        elif base in CODE_OF:
            b, field = CODE_OF[base]
            if stars:
                out.append(("mut", n, b)); pre.append(f"{base} {n}_c = 0;"); args.append(f"&{n}_c")
            else:
                out.append(("", n, b)); args.append(f"({base}){n}")
        elif base in RECORD_OF:
            mut = "mut" if stars and name != "convertDateTimeToEpoch" else ""
            out.append((mut, n, RECORD_OF[base]))
            args.append(f"({base_c(base)}*){n}" if stars else f"*(const {base_c(base)}*){n}")
        elif pname == "whence":
            out.append(("", n, "Whence")); args.append(f"(int){n}")
        else:
            blood = {"int": "i32", "int32_t": "i32", "unsigned int": "u32", "uint32_t": "u32", "float": "f32",
                     "MIDINote": "f32", "bool": "bool", "size_t": "u32", "uint8_t": "u8", "int16_t": "i16",
                     "uint16_t": "u16"}.get(base)
            if blood is None: sys.exit(f"{key}: can't bind parameter `{ctype} {pname}`")
            if stars == 0 and (pname in BOOL_PARAMS or f"{key}.{pname}" in BOOL_PARAMS_AT): blood = "bool"
            if stars > 1 or (stars == 1 and "const" in ctype): sys.exit(f"{key}: can't bind `{ctype} {pname}`")
            out.append(("mut" if stars else "", n, blood))
            args.append(f"({ctype}){n}")
    call = f"pd->{path}->{name}({', '.join(args)})"
    base, stars = ret.replace("const ", "").rstrip("*").strip(), ret.count("*")
    post = [f"*{n} = ({c_scalar(t)}){n}_c;" for a, n, t in out if a == "mut" and any(t == b for b, _ in CODE_OF.values())]
    if ret == "void": blood, value = "", None
    elif base in HANDLE_OF and stars == 1: blood, value = HANDLE_OF[base], f"(uint64_t)(uintptr_t){call}"
    elif ret in ("const char*", "char*"): blood, value = "Option<str>", call
    elif ret == "void*": blood, value = "u32", f"(uint32_t)(uintptr_t){call}"
    elif ret == "uint8_t*": blood, value = M % "u8", call
    elif base in ENUM_OF: blood, value = ENUM_OF[base], f"(uint32_t){call}"
    elif base in CODE_OF: blood, value = CODE_OF[base][0], call
    elif base in RECORD_OF and not stars:
        out.append(("mut", "out", RECORD_OF[base]))
        blood, value, call = "", None, f"*({base_c(base)}*)out = {call}"
    elif ret == "int" and BOOL_RETURNS.search(name): blood, value = "bool", f"{call} != 0"
    else:
        blood = {"int": "i32", "int32_t": "i32", "unsigned int": "u32", "uint32_t": "u32", "float": "f32", "bool": "bool",
                 "size_t": "u32", "uint8_t": "u8", "int16_t": "i16"}.get(ret)
        if blood is None: sys.exit(f"{key}: can't bind result `{ret}`")
        value = call
    if value is None: body = pre + [call + ";"] + post
    elif post: body = pre + [f"{c_return(blood)} result = {value};"] + post + ["return result;"]
    else: body = pre + [f"return {value};"]
    return Op(service, op_name(table, name), out, blood, [f"`playdate->{path}->{name}`"] + ([NOTES[f"{table}.{name}"]] if f"{table}.{name}" in NOTES else []), body)

def base_c(base): return {"accessReply": "enum accessReply", "MicSource": "enum MicSource", "LuaType": "enum LuaType",
                          "PDDateTime": "struct PDDateTime"}.get(base, base)

def hand(service, covers, doc, signature):
    m = re.match(r"^(\w+)\((.*)\)(?: -> (\S+))?$", signature)
    params = []
    for p in split_top_ticks(m.group(2)):
        a, rest = ("mut", p[4:]) if p.startswith("mut ") else ("", p)
        n, t = rest.split(": ", 1)
        if t.startswith("`"): t = cfn(t.strip("`"))
        elif t in CALLBACKS: t = cfn(CALLBACKS[t])
        params.append((a, n, t))
    path = next((p for s, p in TABLES.values() if s == service), None)
    docs = ([doc] if doc else []) + [f"`playdate->{path}->{c}`" for c in covers.split()]
    return Op(service, m.group(1), params, m.group(3) or "", docs)

def split_top_ticks(s):
    hidden = []
    s = re.sub(r"`[^`]*`", lambda m: hidden.append(m.group(0)) or f"@{len(hidden) - 1}@", s)
    return [re.sub(r"@(\d+)@", lambda m: hidden[int(m.group(1))], p) for p in split_top(s)]

# ---- Writing -----------------------------------------------------------------

NOTE = "Generated by tools/gen_bindings.py from Playdate SDK %s. Don't edit."

def main():
    argv = [a for a in sys.argv[1:] if a != "--check"]
    check = "--check" in sys.argv
    sdk = argv[0] if argv else os.environ.get("PLAYDATE_SDK_PATH") or find_sdk()
    text = read_headers(sdk)
    version = open(os.path.join(sdk, "VERSION.txt")).read().strip()
    tables = parse_tables(text)
    problems = [f"unknown table {t}" for t in tables if t not in TABLES] + [f"no table {t}" for t in TABLES if t not in tables]

    known = {c for _, (_, s) in ENUMS.items() for c, _ in pairs(s)} | {c for _, (_, _, s) in CODES.items() for c, _ in pairs(s)}
    problems += [f"enumerator {n} isn't bound" for n in sorted(parse_enumerators(text) - known)]

    services, bound, by_hand = {}, 0, 0
    for table, funcs in tables.items():
        if table not in TABLES: continue
        service = TABLES[table][0]
        ops = services.setdefault(service, [])
        rows = HAND.get(service, [])
        covered = {c for covers, _, _ in rows for c in covers.split()}
        names = {f[0] for f in funcs}
        problems += [f"{table}.{c} isn't in the SDK" for c in covered - names]
        for name, ret, params in funcs:
            if f"{table}.{name}" in OMIT: continue
            if name in covered: by_hand += 1
            else:
                bound += 1
                ops.append(generate(table, name, ret, params))
        ops += [hand(service, *row) for row in rows]
    problems += [f"omitted {k} isn't in the SDK" for k in OMIT if k.split(".")[1] not in {f[0] for f in tables.get(k.split(".")[0], [])}]
    for own in ("Memory", "Net"): services[own] = [hand(own, *row) for row in HAND[own]]
    for service, ops in services.items():
        seen = [o.name for o in ops]
        problems += [f"{service}.{n} is bound twice" for n in sorted({n for n in seen if seen.count(n) > 1})]
    if problems: sys.exit("\n".join(problems))

    files = {
        "src/api.blood": blood_file(services, version),
        "c/api.h": header_file(services, version),
        "c/api.c": source_file(services, version),
    }
    stale = []
    for path, content in files.items():
        full = os.path.join(ROOT, path)
        if check:
            if not os.path.exists(full) or open(full, encoding="utf-8").read() != content: stale.append(path)
        else:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            open(full, "w", encoding="utf-8").write(content)
    if stale: sys.exit(f"out of date: {', '.join(stale)}; run tools/gen_bindings.py")
    total = sum(len(f) for f in tables.values())
    print(f"SDK {version}: {total} functions, {bound} generated, {by_hand} by hand, {len(OMIT)} omitted:")
    for k, why in OMIT.items(): print(f"  {k}: {why}")

def find_sdk():
    try:
        for line in open(os.path.expanduser("~/.Playdate/config")):
            if line.startswith("SDKRoot"): return line.split(None, 1)[1].strip()
    except OSError: pass
    sys.exit("Playdate SDK not found; set PLAYDATE_SDK_PATH")

def blood_file(services, version):
    o = [f"// {NOTE % version}\nnamespace playdate\n"]
    for c, (b, doc) in list(HANDLES.items()) + [(None, x) for x in OWN_HANDLES.items()]:
        o.append(f"/// {doc}\n@repr(transparent) @derive(Copy, Eq)\npub struct {b} {{ pub raw: u64 }}\n")
        o.append(f"pub fn {b}.none() -> {b} {{ {b} {{ raw: 0 }} }}\npub fn {b}.is_none(x: {b}) -> bool {{ x.raw == 0 }}\n")
        if c:
            o.append(f"/// What a C callback's pointer to a `{b}` points at.\n@repr(C) @derive(Copy)\npub struct {b}Data {{ priv opaque: u8 }}\n")
            o.append(f"/// The `{b}` a C callback was given.\npub fn {b}.from_ptr(p: std.ffi.MutPtr<{b}Data>) -> {b} {{ {b} {{ raw: p.raw() }} }}\n")
        for method, wide in WIDEN.get(b, []):
            o.append(f"pub fn {b}.{method}(x: {b}) -> {wide} {{ {wide} {{ raw: x.raw }} }}\n")
    for name in OPAQUE:
        o.append(f"/// Only ever behind a pointer.\n@repr(C) @derive(Copy)\npub struct {name} {{ priv opaque: u8 }}\n")
    for c, (b, s) in ENUMS.items():
        if b: o.append(f"/// `{c}`\n@repr(C, u32) @derive(Copy, Eq)\npub enum {b} {{ {', '.join(v for _, v in pairs(s))} }}\n")
    for c, (b, t, s) in CODES.items():
        f = "code" if t == "i32" else "bits"
        o.append(f"/// {CODE_DOCS[b]}\n@repr(transparent) @derive(Copy, Eq)\npub struct {b} {{ pub {f}: {t} }}\n")
        for i, (cn, v) in enumerate(pairs(s)): o.append(f"pub const {v}: {b} = {b} {{ {f}: {code_value(c, cn, i)} }}\n")
        if f == "bits":
            o.append(f"/// Whether any of `other` is in the set.\npub fn {b}.has(x: {b}, other: {b}) -> bool {{ x.bits & other.bits != 0 }}\n")
            o.append(f"pub fn {b}.with(x: {b}, other: {b}) -> {b} {{ {b} {{ bits: x.bits | other.bits }} }}\n")
    recs = [(b, doc, f) for b, doc, f in RECORDS.values()] + [(b, doc, f) for b, (doc, f) in OWN_RECORDS.items()]
    zero = {"f32": "0.0", "bool": "false"}
    for b, doc, f in recs:
        body = "\n".join(f"    pub {n}: {t}" for n, t in fields(f))
        o.append(f"/// {doc}\n@repr(C) @derive(Copy)\npub struct {b} {{\n{body}\n}}\n")
        def z(t):
            if t in zero: return zero[t]
            if t in BLOOD_HANDLES or t in BLOOD_RECORDS: return f"{t}.none()" if t in BLOOD_HANDLES else f"{t}.zero()"
            for e, s in ENUMS.values():
                if e == t: return "." + pairs(s)[0][1]
            return "0"
        o.append(f"/// All zeros, to pass as `mut`.\npub fn {b}.zero() -> {b} {{\n    {b} {{ {', '.join(f'{n}: {z(t)}' for n, t in fields(f))} }}\n}}\n")
    for service, ops in services.items():
        path = next((f"`playdate->{p}`" for s, p in TABLES.values() if s == service), "")
        o.append(f"/// {SERVICE_DOCS.get(service, path)}\npub extern service {service} {{\n{''.join(x.blood() for x in ops)}}}\n")
    o.append("/// Everything a Playdate can do.\npub bundle Api = {\n" + "".join(f"    {s}\n" for s in services).replace("\n    ", ",\n    ").rstrip() + "\n}\n")
    return "\n".join(o)

def code_value(c, name, i):
    if c == "PDNetErr": return -i
    if name in ("kNone",): return 0
    if name == "kAllPeripherals": return 65535
    return 1 << (i - 1 if c == "PDPeripherals" else i)

def header_file(services, version):
    o = [f"// {NOTE % version}\n#pragma once\n#include <stdbool.h>\n#include <stddef.h>\n#include <stdint.h>\n",
         "typedef void (*pdb_fn)(void); // Any C function; each shim casts it back.\n"]
    for b, f in [(r[0], r[2]) for r in RECORDS.values()] + [(b, r[1]) for b, r in OWN_RECORDS.items()]:
        o.append(f"typedef struct {{ {' '.join((c_scalar(t) or 'pdb_' + t) + ' ' + n + ';' for n, t in fields(f))} }} pdb_{b};")
    for service, ops in services.items():
        o.append(f"\n// {service}")
        o += [x.prototype() + ";" for x in ops]
    return "\n".join(o) + "\n"

def source_file(services, version):
    o = [f"// {NOTE % version}\n#include \"pdb.h\"\n"]
    for c, (_, s) in ENUMS.items():
        o += [f"_Static_assert((int){n} == {i}, \"{n}\");" for i, (n, _) in enumerate(pairs(s))]
    for c, (_, _, s) in CODES.items():
        o += [f"_Static_assert((int){n} == {code_value(c, n, i)}, \"{n}\");" for i, (n, _) in enumerate(pairs(s))]
    for c, (b, _, _) in RECORDS.items():
        o.append(f"_Static_assert(sizeof({base_c(c)}) == sizeof(pdb_{b}), \"{c}\");")
    for service, ops in services.items():
        gen = [x for x in ops if x.body]
        if not gen: continue
        o.append(f"\n// {service}")
        for x in gen: o.append(f"{x.prototype()} {{ {' '.join(x.body)} }}")
    return "\n".join(o) + "\n"

main()
