from typing import Literal, TypedDict, overload

from pywintypes import HANDLE, SECURITY_DESCRIPTOR, SID
from pywintypes import SECURITY_ATTRIBUTES as SECURITY_ATTRIBUTES

TOKEN_QUERY: int
TokenUser: Literal[1]
TokenStatistics: Literal[10]
SDDL_REVISION_1: int
OWNER_SECURITY_INFORMATION: int
DACL_SECURITY_INFORMATION: int
ACCESS_ALLOWED_ACE_TYPE: int

class TokenStatisticsInformation(TypedDict):
    AuthenticationId: int

def OpenProcessToken(process: HANDLE, access: int) -> HANDLE: ...
@overload
def GetTokenInformation(token: HANDLE, kind: Literal[1]) -> tuple[SID, int]: ...
@overload
def GetTokenInformation(token: HANDLE, kind: Literal[20]) -> int: ...
@overload
def GetTokenInformation(
    token: HANDLE, kind: Literal[10]
) -> TokenStatisticsInformation: ...
def ConvertSidToStringSid(sid: SID) -> str: ...
def ConvertStringSecurityDescriptorToSecurityDescriptor(
    value: str, revision: int
) -> SECURITY_DESCRIPTOR: ...
def GetFileSecurity(path: str, information: int) -> SECURITY_DESCRIPTOR: ...
