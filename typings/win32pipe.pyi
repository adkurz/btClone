from pywintypes import HANDLE, OVERLAPPED, SECURITY_ATTRIBUTES

PIPE_ACCESS_DUPLEX: int
PIPE_TYPE_MESSAGE: int
PIPE_READMODE_MESSAGE: int

def CallNamedPipe(name: str, data: bytes, size: int, timeout: int) -> bytes: ...
def SetNamedPipeHandleState(
    handle: HANDLE, mode: int, count: None, timeout: None
) -> None: ...
def TransactNamedPipe(
    handle: HANDLE, data: bytes, buffer: bytearray, overlapped: OVERLAPPED
) -> tuple[int, bytearray]: ...
def CreateNamedPipe(
    name: str,
    open_mode: int,
    pipe_mode: int,
    instances: int,
    output_size: int,
    input_size: int,
    timeout: int,
    attributes: SECURITY_ATTRIBUTES,
) -> HANDLE: ...
def ConnectNamedPipe(handle: HANDLE, overlapped: OVERLAPPED) -> int: ...
def DisconnectNamedPipe(handle: HANDLE) -> None: ...
def PeekNamedPipe(handle: int, size: int) -> tuple[bytes, int, int]: ...
