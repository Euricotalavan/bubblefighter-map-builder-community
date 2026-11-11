"""Retain the v0 editor; exchange a snapshot with the GPU sandbox on 3D-tab entry.

No user project file is overwritten by the preview. The v0 window is withdrawn
while 3D owns the snapshot; a validated return becomes ONE v0 undo transaction.
"""
from pathlib import Path
import copy, ctypes, json, os, queue, threading, time, uuid, math
from tkinter import ttk, messagebox
import engine as e

def restore_float_roundoff(before, after):
    """Keep original numeric leaves for <=4 ULP JSON roundoff, not real edits.

    Full-precision Godot JSON still differs by one ULP for a few decimal inputs.
    Preserve original coordinates instead of creating a false undo operation.
    Added/removed objects and changes beyond four ULP remain authoring edits.
    """
    if type(before) in (int,float) and type(after) in (int,float):
        a,b=float(before),float(after)
        if math.isfinite(a) and math.isfinite(b) and abs(a-b)<=4*max(math.ulp(a),math.ulp(b)):
            return copy.deepcopy(before)
        return copy.deepcopy(after)
    if isinstance(before,dict) and isinstance(after,dict):
        return {k:restore_float_roundoff(before[k],v) if k in before else copy.deepcopy(v) for k,v in after.items()}
    if isinstance(before,list) and isinstance(after,list):
        if all(isinstance(v,dict) and 'id' in v for v in before+after):
            originals={v['id']:v for v in before}
            return [restore_float_roundoff(originals[v['id']],v) if v['id'] in originals else copy.deepcopy(v) for v in after]
        if len(before)==len(after):return [restore_float_roundoff(a,b) for a,b in zip(before,after)]
    return copy.deepcopy(after)


def atomic_json(path, value):
    path = Path(path)
    temp = path.with_suffix('.pending')
    e.save_json(temp, value)
    os.replace(temp, path)


def host_alive(pid):
    if not pid:
        return True
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x100000, False, int(pid))
    if not handle:
        return False
    try:
        return kernel.WaitForSingleObject(handle, 0) == 258
    finally:
        kernel.CloseHandle(handle)


class OrthoWorkflow:
    def __init__(self, editor, request, baker):
        self.ed, self.root, self.request, self.bake = editor, editor.root, request, baker
        self.work = Path(request['work'])
        self.results = queue.Queue()
        self.active = None
        self.checks = []
        self.cycles = 0
        self.started = time.monotonic()
        self.qa = request.get('qa_auto', False)
        self.host_failed = False
        self.before = None
        # Remove only the old CPU preview page contents. All v0 authoring widgets,
        # drag handlers, materials, install controls and undo implementation remain.
        editor.draw3d = lambda: None
        editor.navigation.keys.clear()
        for child in editor.preview_page.winfo_children():
            child.pack_forget()
        ttk.Label(editor.preview_page, text='3D 預覽使用新版角色沙盒\nWASD 走路、F 飛行；Esc → 回俯視編輯會帶回修改。',
                  font=('Microsoft JhengHei UI', 14), justify='center').pack(expand=True)
        ttk.Button(editor.preview_page, text='開啟 3D 角色預覽', command=self.start).pack(pady=25)
        editor.tabs.tab(editor.preview_page, text='3D 預覽｜角色走路／飛行')
        editor.tabs.bind('<<NotebookTabChanged>>', self.tab_changed)
        editor.tabs.select(editor.canvas)
        self.root.title('泡泡戰士地圖建置工具 v1.0.0-alpha12｜俯視編輯 → 3D 角色預覽')
        editor.status.set('保留 v0 俯視拖放；點 3D 預覽進角色沙盒，返回時同步工程，可復原。')
        if self.qa:
            self.root.withdraw()
            self.root.after(350, self.qa_begin)
        self.root.after(40, self.poll)

    def check(self, name, passed):
        self.checks.append({'name': name, 'pass': bool(passed)})

    def tab_changed(self, event=None):
        self.ed.navigation.keys.clear()
        if self.ed.tabs.select() == str(self.ed.preview_page):
            self.start()

    def start(self):
        if self.active or self.ed.busy:
            return
        if self.host_failed or not host_alive(self.request.get('host_pid')):
            self.host_failed = True
            self.ed.tabs.select(self.ed.canvas)
            messagebox.showerror('3D 主程式已結束', '俯視編輯仍可使用及存檔。請儲存工程後重開新版 EXE，才能再次進入3D預覽。')
            return
        token = uuid.uuid4().hex
        folder = self.work / ('preview-' + token)
        folder.mkdir()
        self.before = copy.deepcopy(self.ed.scene)
        self.active = {'token': token, 'folder': str(folder), 'phase': 'baking'}
        self.ed.busy = True
        self.ed.status.set('正在將目前工程交給 GPU 預覽；原檔不會被覆寫。')
        def worker(scene):
            try:
                e.save_json(folder / 'input.bfmap.json', scene)
                packet = self.bake(scene, folder / 'runtime')['packet']
                self.results.put((token, packet, None))
            except Exception as error:
                self.results.put((token, None, str(error)))
        threading.Thread(target=worker, args=(copy.deepcopy(self.before),), daemon=True).start()

    def fail(self, text):
        self.ed.busy = False
        self.active = None
        self.ed.tabs.select(self.ed.canvas)

        if not self.qa:
            self.root.deiconify()
            messagebox.showerror('3D 預覽未套用', text + '\n俯視工程保持原狀；工作記錄保留於：\n' + str(self.work))
        self.ed.status.set(text)
        if self.qa:
            self.check(text, False)
            self.finish_qa()

    def accept_return(self, value):
        if value.get('token') != self.active['token']:
            raise ValueError('預覽工作編號不一致')
        if not value.get('ok'):
            raise ValueError(value.get('error', '預覽沒有完成'))
        source = Path(value['scene_path']).resolve()
        if not source.is_relative_to(Path(self.active['folder']).resolve()):
            raise ValueError('返回工程不在本次工作目錄')
        scene = json.loads(source.read_text('utf-8'))
        e.validate(scene, placement=False)
        scene = restore_float_roundoff(self.before, scene)
        # Godot stamps its editorVersion even when the user only walks around.
        # That provenance update alone is NOT an authoring edit or an undo step.
        changed = ({k: v for k, v in scene.items() if k != 'editorVersion'} !=
                   {k: v for k, v in self.before.items() if k != 'editorVersion'})
        if changed:
            self.ed.snapshot()
            self.ed.scene = scene
            if scene.get('reader_open_id') != self.before.get('reader_open_id'):self.ed.filename = None
            self.ed.reset_visibility()
            self.ed.selected = self.ed.selected if any(o['id'] == self.ed.selected for o in scene['objects']) else 'floor'
        self.ed.busy = False
        self.ed.refresh()
        self.ed.tabs.select(self.ed.canvas)
        if value.get('open_panel')=='map_presentation':
            self.root.after(120,lambda:self.ed.native_panel.open_presentation())
        self.ed.status.set('已回俯視編輯；3D 修改已接回（Ctrl+Z 可復原）' if changed else '已回俯視編輯；工程內容沒有變更。')
        self.active = None
        self.cycles += 1
        if not self.qa:
            self.root.deiconify()
            self.root.lift()
            self.ed.canvas.focus_set()
        else:
            self.qa_return(changed)

    def poll(self):
        try:
            if self.qa and time.monotonic() - self.started > 70:
                self.fail('workflow QA timed out')
                return
            if self.active and not host_alive(self.request.get('host_pid')):
                self.host_failed = True
                self.fail('3D 主程式已結束，保留俯視工程及交接快照。')
            while not self.results.empty():
                token, packet, error = self.results.get_nowait()
                if not self.active or token != self.active['token']:
                    continue
                if error:
                    self.fail(error)
                    break
                self.active['phase'] = 'preview'
                folder = Path(self.active['folder'])
                command = dict(token=token, packet=packet, return_file=str(folder / 'return.json'),
                               return_scene=str(folder / 'return.bfmap.json'), qa_auto=self.qa, cycle=self.cycles + 1, game_root=self.ed.map_panel.source_path.get())
                atomic_json(self.work / 'preview-request.json', command)
                self.root.withdraw()
            if self.active and self.active['phase'] == 'preview':
                file = Path(self.active['folder']) / 'return.json'
                if file.exists():
                    self.accept_return(json.loads(file.read_text('utf-8')))
        except Exception as error:
            self.fail(str(error))
        if self.root.winfo_exists():
            self.root.after(40, self.poll)

    def qa_begin(self):
        self.check('v0 starts on original top-view canvas', self.ed.tabs.select() == str(self.ed.canvas))
        self.check('v0 library, map source, texture and install controls retained', all(hasattr(self.ed, k) for k in ['basic_panel', 'map_panel', 'library_panel', 'install_button']))
        self.original = copy.deepcopy(self.ed.scene)
        self.ed.basic_panel.add('box')
        self.qa_id = self.ed.selected
        self.qa_position = list(self.ed.selected_object()['position'])
        self.check('original top-view add command inserts object', len(self.ed.scene['objects']) == len(self.original['objects']) + 1)
        self.ed.scene['installation'] = {'id': 188, 'key': 'QA_ONLY', 'game_root': 'QA_ONLY'}
        self.history_before_preview = len(self.ed.undo)
        self.ed.tabs.select(self.ed.preview_page)  # real ttk tab event, not direct start()

    def qa_return(self, changed):
        if self.cycles == 1:
            self.check('first walk-only preview ignores version stamp', not changed and self.ed.scene == self.before)
            self.check('first walk-only preview adds no undo history', len(self.ed.undo) == self.history_before_preview)
            self.ed.tabs.select(self.ed.preview_page)
        elif self.cycles == 2:
            self.check('3D change returns to original top-view canvas', changed and self.ed.tabs.select() == str(self.ed.canvas))
            obj = self.ed.selected_object()
            self.check('GPU edit returns correct object position', obj and abs(obj['position'][0] - self.qa_position[0] - 7) < .00001)
            self.check('installation ownership metadata stays integer', type(self.ed.scene['installation']['id']) is int)
            self.ed.un_do()
            self.check('3D return is one v0 undo transaction', self.ed.selected_object()['position'] == self.qa_position)
            self.ed.re_do()
            self.check('v0 redo restores GPU edit', abs(self.ed.selected_object()['position'][0] - self.qa_position[0] - 7) < .00001)
            self.history_count = len(self.ed.undo)
            self.ed.tabs.select(self.ed.preview_page)
        else:
            self.check('second preview cycle returns without duplicate objects', not changed and len(self.ed.scene['objects']) == len(self.original['objects']) + 1)
            self.check('unchanged preview adds no undo history', len(self.ed.undo) == self.history_count)
            self.finish_qa()

    def finish_qa(self):
        report = {'checks': self.checks, 'failed': sum(not c['pass'] for c in self.checks), 'preview_cycles': self.cycles}
        atomic_json(self.work / 'workflow-ui-tests.json', report)
        self.ed.busy = False
        self.root.after(80, self.ed.close)
