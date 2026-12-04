import os

app = defines["app"]
name = os.path.basename(app)
files = [app]
symlinks = {"Applications": "/Applications"}
icon = defines["icon"]
background = defines["background"]
window_rect = ((200, 120), (660, 400))
default_view = "icon-view"
show_status_bar = False
show_tab_view = False
show_toolbar = False
show_pathbar = False
show_sidebar = False
icon_size = 112
text_size = 13
icon_locations = {name: (180, 200), "Applications": (480, 200), ".background.tiff": (800, 110), ".VolumeIcon.icns": (800, 260)}
hide_extensions = [name]
format = "UDZO"
