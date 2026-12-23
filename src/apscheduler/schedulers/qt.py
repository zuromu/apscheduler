from importlib import import_module
from itertools import product
from threading import get_ident

from apscheduler.schedulers.base import BaseScheduler

for version, pkgname in product(range(6, 1, -1), ("PySide", "PyQt")):
    try:
        qtcore = import_module(pkgname + str(version) + ".QtCore")
    except ImportError:
        pass
    else:
        QTimer = qtcore.QTimer
        break
else:
    raise ImportError("QtScheduler requires either PySide/PyQt (v6 to v2) installed")

Slot = getattr(qtcore, "Slot", None) or qtcore.pyqtSlot
QueuedConnection = getattr(qtcore.Qt, "ConnectionType", qtcore.Qt).QueuedConnection


class _WakeupReceiver(qtcore.QObject):
    def __init__(self, scheduler):
        super().__init__()
        self._scheduler = scheduler

    @Slot()
    def wakeup(self):
        self._scheduler._start_timer(0)

    @Slot()
    def stop(self):
        self._scheduler._stop_timer()


class QtScheduler(BaseScheduler):
    """A scheduler that runs in a Qt event loop."""

    _timer = None
    _timer_thread = None
    _wakeup_receiver = None

    def _create_timer(self):
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._process_jobs)
        self._timer_thread = get_ident()
        self._wakeup_receiver = _WakeupReceiver(self)

    def start(self, paused=False):
        if self._timer is None:
            self._create_timer()
        super().start(paused)

    def shutdown(self, *args, **kwargs):
        super().shutdown(*args, **kwargs)
        if self._timer is not None and get_ident() != self._timer_thread:
            qtcore.QMetaObject.invokeMethod(
                self._wakeup_receiver, "stop", QueuedConnection
            )
        else:
            self._stop_timer()

    def _start_timer(self, wait_seconds):
        self._stop_timer()
        if wait_seconds is not None:
            if self._timer is None:
                self._create_timer()
            wait_time = min(int(wait_seconds * 1000), 2147483647)
            self._timer.start(wait_time)

    def _stop_timer(self):
        if self._timer is not None:
            self._timer.stop()

    def wakeup(self):
        if self._timer is None or get_ident() == self._timer_thread:
            self._start_timer(0)
        else:
            qtcore.QMetaObject.invokeMethod(
                self._wakeup_receiver, "wakeup", QueuedConnection
            )

    def _process_jobs(self):
        wait_seconds = super()._process_jobs()
        self._start_timer(wait_seconds)
