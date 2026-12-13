"""Optional Tk appearance controller. No persistence or service activation."""
from tkinter import ttk,font


class Appearance:
    def __init__(self,root):
        self.root=root
        self.style=ttk.Style(root)
        self.system=self.style.theme_use()
        self.background=root.cget('background')
        self.fonts={name:font.nametofont(name,root=root).cget('size') for name in font.names(root)}
        self.rowheight=self.style.lookup('Treeview','rowheight') or 20
        for name,bg,fg,field,selected in (
            ('einstein-light','#f5f6f8','#17212c','#ffffff','#d6e5f3'),
            ('einstein-dark','#252a32','#edf0f3','#303640','#465c76')):
            self.style.theme_create(name,parent='clam',settings={
                '.':{'configure':{'background':bg,'foreground':fg,'fieldbackground':field}},
                'TFrame':{'configure':{'background':bg}},
                'TLabel':{'configure':{'background':bg,'foreground':fg}},
                'TButton':{'configure':{'background':field,'foreground':fg},
                           'map':{'background':[('active',selected)]}},
                'Treeview':{'configure':{'background':field,'fieldbackground':field,'foreground':fg},
                            'map':{'background':[('selected',selected)],'foreground':[('selected',fg)]}},
                'Treeview.Heading':{'configure':{'background':bg,'foreground':fg}},
                'TCombobox':{'configure':{'fieldbackground':field,'foreground':fg},
                             'map':{'fieldbackground':[('readonly',field)],'foreground':[('readonly',fg)]}},
                'TSpinbox':{'configure':{'fieldbackground':field,'foreground':fg}}
            })

    def apply(self,theme,scale):
        if theme not in ('system','light','dark') or type(scale) is not int or not 75<=scale<=200:
            raise ValueError('invalid appearance')
        self.style.theme_use(self.system if theme=='system' else 'einstein-'+theme)
        self.root.configure(background=self.background if theme=='system' else
                            ('#252a32' if theme=='dark' else '#f5f6f8'))
        for name,base in self.fonts.items():
            if base:
                size=max(1,round(abs(base)*scale/100))*(1 if base>0 else -1)
                font.nametofont(name,root=self.root).configure(size=size)
        self.style.configure('Treeview',rowheight=max(12,round(int(self.rowheight)*scale/100)))
