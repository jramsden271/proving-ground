#! python 3
# Proving Ground: export the map. Run from Rhino 8 (ScriptEditor, or the command line:
#   _-RunPythonScript "C:\github\jramsden271\proving-ground\rhino\PG_Export.py"
# ). Keep this file in the repo's rhino folder, next to pg_map.py and pg_rhino.py.
import importlib
import os
import sys

import rhinoscriptsyntax as rs
import scriptcontext as sc

try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    HERE = None
if not HERE or not os.path.isfile(os.path.join(HERE, 'pg_rhino.py')):
    HERE = sc.sticky.get('pg_rhino_folder')
if not HERE or not os.path.isfile(os.path.join(HERE, 'pg_rhino.py')):
    HERE = rs.BrowseForFolder(message='Select the proving-ground "rhino" folder (it holds pg_rhino.py)')
if HERE and os.path.isfile(os.path.join(HERE, 'pg_rhino.py')):
    sc.sticky['pg_rhino_folder'] = HERE
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import pg_map
    import pg_rhino
    importlib.reload(pg_map)
    importlib.reload(pg_rhino)  # pick up edits to the scripts without restarting Rhino
    pg_rhino.do_export(HERE)
else:
    print('Proving Ground: could not find pg_rhino.py')
