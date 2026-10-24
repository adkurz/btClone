"""Fixed SQLite statements: every filter value is bound, including optional ones.

Separate statements retain index-backed ordering for large catalogs without
interpolating SQL identifiers or allocating a full in-memory sort.
"""

COUNT = "SELECT count(*) FROM changes WHERE instr(search,?)>0 AND (? IS NULL OR side=?) AND (? IS NULL OR action=?) AND (? IS NULL OR kind=?)"

PAGES = {
    (
        "name",
        False,
    ): "SELECT path,side,action,kind,size FROM changes WHERE instr(search,?)>0 AND (? IS NULL OR side=?) AND (? IS NULL OR action=?) AND (? IS NULL OR kind=?) ORDER BY name,path,side,action,kind LIMIT ? OFFSET ?",
    (
        "name",
        True,
    ): "SELECT path,side,action,kind,size FROM changes WHERE instr(search,?)>0 AND (? IS NULL OR side=?) AND (? IS NULL OR action=?) AND (? IS NULL OR kind=?) ORDER BY name DESC,path DESC,side DESC,action DESC,kind DESC LIMIT ? OFFSET ?",
    (
        "path",
        False,
    ): "SELECT path,side,action,kind,size FROM changes WHERE instr(search,?)>0 AND (? IS NULL OR side=?) AND (? IS NULL OR action=?) AND (? IS NULL OR kind=?) ORDER BY path,side,action,kind LIMIT ? OFFSET ?",
    (
        "path",
        True,
    ): "SELECT path,side,action,kind,size FROM changes WHERE instr(search,?)>0 AND (? IS NULL OR side=?) AND (? IS NULL OR action=?) AND (? IS NULL OR kind=?) ORDER BY path DESC,side DESC,action DESC,kind DESC LIMIT ? OFFSET ?",
    (
        "side",
        False,
    ): "SELECT path,side,action,kind,size FROM changes WHERE instr(search,?)>0 AND (? IS NULL OR side=?) AND (? IS NULL OR action=?) AND (? IS NULL OR kind=?) ORDER BY side,path,action,kind LIMIT ? OFFSET ?",
    (
        "side",
        True,
    ): "SELECT path,side,action,kind,size FROM changes WHERE instr(search,?)>0 AND (? IS NULL OR side=?) AND (? IS NULL OR action=?) AND (? IS NULL OR kind=?) ORDER BY side DESC,path DESC,action DESC,kind DESC LIMIT ? OFFSET ?",
    (
        "action",
        False,
    ): "SELECT path,side,action,kind,size FROM changes WHERE instr(search,?)>0 AND (? IS NULL OR side=?) AND (? IS NULL OR action=?) AND (? IS NULL OR kind=?) ORDER BY action,path,side,kind LIMIT ? OFFSET ?",
    (
        "action",
        True,
    ): "SELECT path,side,action,kind,size FROM changes WHERE instr(search,?)>0 AND (? IS NULL OR side=?) AND (? IS NULL OR action=?) AND (? IS NULL OR kind=?) ORDER BY action DESC,path DESC,side DESC,kind DESC LIMIT ? OFFSET ?",
    (
        "kind",
        False,
    ): "SELECT path,side,action,kind,size FROM changes WHERE instr(search,?)>0 AND (? IS NULL OR side=?) AND (? IS NULL OR action=?) AND (? IS NULL OR kind=?) ORDER BY kind,path,side,action LIMIT ? OFFSET ?",
    (
        "kind",
        True,
    ): "SELECT path,side,action,kind,size FROM changes WHERE instr(search,?)>0 AND (? IS NULL OR side=?) AND (? IS NULL OR action=?) AND (? IS NULL OR kind=?) ORDER BY kind DESC,path DESC,side DESC,action DESC LIMIT ? OFFSET ?",
}
