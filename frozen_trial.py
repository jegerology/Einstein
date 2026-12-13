"""Restricted frozen diagnostic entry; never treats EXE as Python interpreter."""
import sys
from einstein_trial import main


if __name__=='__main__':
    if sys.argv[1:]==['--confirm-generated-native-smoke']:
        import json
        from desktop_smoke import smoke
        from preferences_smoke import smoke as preferences
        print(json.dumps({'desktop':smoke(confirmed=True),'preferences':preferences(confirmed=True)},sort_keys=True))
    else:
        raise SystemExit(main())
