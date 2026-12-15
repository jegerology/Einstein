"""Workspace-scoped OS advisory lock; trusted exclusive local directories only.

The lock file is permanent and empty. Never unlink it: replacing the inode
could allow two holders. OS releases the lock when the process exits.
"""
from contextlib import contextmanager
import os
from pathlib import Path
import stat


class InstanceUnavailable(RuntimeError):
    pass


@contextmanager
def workspace_instance(directory):
    root=Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise InstanceUnavailable('invalid local workspace')
    path=root.resolve()/'.einstein-desktop.lock'
    if path.is_symlink() or getattr(path,'is_junction',lambda:False)():
        raise InstanceUnavailable('unsafe lock path')
    fd=None
    try:
        fd=os.open(path,os.O_RDWR|os.O_CREAT|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0),0o600)
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_size!=0:
            raise InstanceUnavailable('invalid lock file')
        if os.name=='nt':
            import msvcrt
            os.lseek(fd,0,os.SEEK_SET)
            msvcrt.locking(fd,msvcrt.LK_NBLCK,1)
        elif os.name=='posix':
            import fcntl
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        else:
            raise InstanceUnavailable('unsupported platform')
    except OSError as exc:
        if fd is not None:
            os.close(fd)
        raise InstanceUnavailable('lock unavailable or already held') from exc
    except BaseException:
        if fd is not None:
            os.close(fd)
        raise
    try:
        yield
    finally:
        os.close(fd)
