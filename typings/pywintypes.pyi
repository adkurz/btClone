"""Verified subset for pywin32 312; factory/class gaps in types-pywin32."""

class HANDLE:
    def Close(self) -> None: ...
    def __int__(self) -> int: ...

class SID: ...

class ACL:
    def GetAceCount(self) -> int: ...
    def GetAce(self, index: int) -> tuple[tuple[int, int], int, SID]: ...

class SECURITY_DESCRIPTOR:
    def GetSecurityDescriptorOwner(self) -> SID: ...
    def GetSecurityDescriptorDacl(self) -> ACL | None: ...

class SECURITY_ATTRIBUTES:
    SECURITY_DESCRIPTOR: SECURITY_DESCRIPTOR

class OVERLAPPED:
    hEvent: HANDLE

class error(Exception):
    winerror: int
