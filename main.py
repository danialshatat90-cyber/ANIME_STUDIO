"""ANIME STUDIO AI Android launcher (Kivy)."""
from __future__ import annotations

import threading
from decimal import Decimal, InvalidOperation
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from core.budget import PRICES, Ledger, estimate_video
from core.media import require_ffmpeg
from core.pipeline import create_episode
from core.refs import RefStore
from core.wan import WanClient


class AnimeStudioApp(App):
    title = "ANIME STUDIO AI"

    def build(self):
        self.output = Path(self.user_data_dir) / "production"
        self.output.mkdir(parents=True, exist_ok=True)
        self.refs = RefStore(self.output)
        self.selected_character = None
        self.selected_location = None
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(8))
        root.add_widget(Label(text="ANIME STUDIO AI", font_size="24sp", bold=True,
                              size_hint_y=None, height=dp(42)))
        root.add_widget(Label(text="استوديو إنتاج الأنمي", font_size="16sp",
                              size_hint_y=None, height=dp(28)))
        scroll = ScrollView()
        form = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        form.bind(minimum_height=form.setter("height"))

        self.idea = self._field("فكرة الحلقة", "مدينة غامضة تحت البحر", 78)
        self.shots = self._field("عدد اللقطات (1–30)", "4", 48, False)
        self.resolution = self._field("الدقة: 480P / 720P / 1080P", "720P", 48, False)
        self.budget = self._field("سقف الميزانية بالدولار (إلزامي)", "5", 48, False)
        self.api_key = self._field("مفتاح Alibaba DashScope API", "", 54, False, True)
        self.workspace = self._field("Workspace ID", "", 48, False)
        for widget in (self.idea, self.shots, self.resolution, self.budget,
                       self.api_key, self.workspace):
            form.add_widget(widget)

        form.add_widget(Label(text="الصور المرجعية المطلوبة قبل الإنتاج المدفوع",
                              size_hint_y=None, height=dp(30), bold=True))
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        character = Button(text="اختيار صورة الشخصية")
        character.bind(on_release=lambda *_: self.pick_reference("characters"))
        location = Button(text="اختيار صورة الموقع")
        location.bind(on_release=lambda *_: self.pick_reference("locations"))
        row.add_widget(character); row.add_widget(location); form.add_widget(row)
        self.ref_status = Label(text="لم يتم اختيار الصور المرجعية بعد.",
                                size_hint_y=None, height=dp(48))
        form.add_widget(self.ref_status)
        save_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        save = Button(text="حفظ الصور المرجعية")
        save.bind(on_release=lambda *_: self.save_references())
        approve = Button(text="اعتماد الصور")
        approve.bind(on_release=lambda *_: self.approve_references())
        save_row.add_widget(save); save_row.add_widget(approve); form.add_widget(save_row)

        estimate = Button(text="احسب التكلفة", size_hint_y=None, height=dp(48))
        estimate.bind(on_release=lambda *_: self.run_task(self.do_estimate))
        form.add_widget(estimate)
        self.confirm_paid = CheckBox(active=False, size_hint=(None, None), size=(dp(36), dp(36)))
        confirm_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        confirm_row.add_widget(self.confirm_paid)
        confirm_row.add_widget(Label(text="أوافق على إرسال طلبات مدفوعة إلى Wan 3.0 ضمن سقف الميزانية.",
                                     halign="right"))
        form.add_widget(confirm_row)
        produce = Button(text="بدء إنتاج الحلقة عبر Wan 3.0", size_hint_y=None, height=dp(54))
        produce.bind(on_release=lambda *_: self.run_task(self.do_paid_production))
        form.add_widget(produce)
        self.status = Label(text="جاهز. احسب التكلفة أولاً. لا يتم إرسال طلب مدفوع دون موافقتك.",
                            size_hint_y=None, height=dp(110), halign="right", valign="middle")
        self.status.bind(size=lambda w, *_: setattr(w, "text_size", (w.width, None)))
        form.add_widget(self.status)
        form.add_widget(Label(text="مهم: يتطلب دمج ملفات MP4 وجود ffmpeg وffprobe متوافقين مع Android ARM64.\nلا ترفع مفتاح API إلى GitHub ولا تشاركه.",
                              size_hint_y=None, height=dp(68), halign="right", valign="middle"))
        scroll.add_widget(form); root.add_widget(scroll)
        return root

    def _field(self, hint, value, height, multiline=True, password=False):
        return TextInput(hint_text=hint, text=value, multiline=multiline, password=password,
                         size_hint_y=None, height=dp(height), padding=(dp(10), dp(9)),
                         font_size="15sp")

    def pick_reference(self, kind):
        chooser = FileChooserListView(path="/storage/emulated/0", filters=["*.png", "*.jpg", "*.jpeg", "*.webp"])
        layout = BoxLayout(orientation="vertical", spacing=dp(6))
        layout.add_widget(chooser)
        buttons = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        popup = Popup(title="اختر صورة مرجعية", content=layout, size_hint=(.95, .9))
        cancel = Button(text="إلغاء")
        choose = Button(text="اختيار")
        cancel.bind(on_release=popup.dismiss)
        def accept(*_):
            if chooser.selection:
                if kind == "characters": self.selected_character = Path(chooser.selection[0])
                else: self.selected_location = Path(chooser.selection[0])
                self.ref_status.text = f"الشخصية: {self.selected_character or '—'}\nالموقع: {self.selected_location or '—'}"
                popup.dismiss()
        choose.bind(on_release=accept)
        buttons.add_widget(cancel); buttons.add_widget(choose); layout.add_widget(buttons)
        popup.open()

    def save_references(self):
        try:
            if not self.selected_character or not self.selected_location:
                raise ValueError("اختر صورة الشخصية وصورة الموقع أولاً.")
            self.refs.add("characters", "Sami", self.selected_character)
            self.refs.add("locations", "المدينة", self.selected_location)
            self.ref_status.text = "تم حفظ الصورتين. اضغط اعتماد الصور قبل الإنتاج."
        except Exception as exc:
            self.status.text = f"تعذّر حفظ الصور: {exc}"

    def approve_references(self):
        try:
            count = self.refs.approve()
            self.ref_status.text = f"تم اعتماد {count} صورة مرجعية."
        except Exception as exc:
            self.status.text = f"تعذّر اعتماد الصور: {exc}"

    def run_task(self, fn):
        self.status.text = "جارٍ التنفيذ…"
        threading.Thread(target=self._worker, args=(fn,), daemon=True).start()

    def _worker(self, fn):
        try:
            result = fn()
            Clock.schedule_once(lambda _dt: setattr(self.status, "text", str(result)), 0)
        except Exception as exc:
            message = f"تعذّر التنفيذ: {exc}"
            Clock.schedule_once(lambda _dt: setattr(self.status, "text", message), 0)

    def _values(self):
        idea = self.idea.text.strip()
        if not idea: raise ValueError("اكتب فكرة الحلقة أولاً.")
        try: shots = int(self.shots.text.strip())
        except ValueError as exc: raise ValueError("عدد اللقطات يجب أن يكون رقماً صحيحاً.") from exc
        if not 1 <= shots <= 30: raise ValueError("عدد اللقطات يجب أن يكون بين 1 و30.")
        resolution = self.resolution.text.strip().upper()
        if resolution not in PRICES: raise ValueError("الدقة المتاحة: 480P أو 720P أو 1080P.")
        return idea, shots, resolution

    def _script(self, idea, shots):
        return {"title": "حلقة جديدة", "summary": idea,
                "characters": [{"name": "Sami", "look": "شخصية أنمي بشعر أسود ووشاح أحمر"}],
                "locations": [{"name": "المدينة", "look": "مدينة حجرية ليلية تحت البحر"}],
                "shots": [{"seconds": 5, "visual": f"{idea}، لقطة أنمي سينمائية رقم {i+1}",
                           "characters": ["Sami"], "location": "المدينة", "dialogue": ""}
                          for i in range(shots)]}

    def do_estimate(self):
        idea, shots, resolution = self._values()
        once, worst = estimate_video(self._script(idea, shots)["shots"], resolution)
        return f"تكلفة محاولة واحدة: {once}$\nالحد الأعلى النظري لثلاث محاولات: {worst}$\nلم يتم إرسال أي طلب مدفوع."

    def do_paid_production(self):
        if not self.confirm_paid.active:
            raise ValueError("فعّل مربع الموافقة قبل إرسال أي طلب مدفوع.")
        idea, shots, resolution = self._values()
        key, workspace = self.api_key.text.strip(), self.workspace.text.strip()
        if not key or not workspace: raise ValueError("أدخل مفتاح API وWorkspace ID.")
        try: limit = Decimal(self.budget.text.strip())
        except (InvalidOperation, ValueError) as exc: raise ValueError("أدخل ميزانية رقمية صحيحة.") from exc
        if not limit.is_finite() or limit <= 0: raise ValueError("الميزانية يجب أن تكون أكبر من صفر.")
        script = self._script(idea, shots)
        self.refs.check(script)  # Fail before any charge if references are missing/unapproved.
        require_ffmpeg()         # Fail before any paid request if Android media tools are absent.
        client = WanClient(api_key=key, workspace_id=workspace)
        final = create_episode(idea, shots, self.output, script=script, client=client,
                               resolution=resolution, budget=limit)
        return f"اكتمل إنتاج الحلقة: {final}"


if __name__ == "__main__":
    AnimeStudioApp().run()
