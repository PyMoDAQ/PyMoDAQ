# -*- coding: utf-8 -*-
#
# Configuration file for the Sphinx documentation builder.
#
# This file does only contain a selection of the most common options. For a
# full list see the documentation:
# http://www.sphinx-doc.org/en/stable/config

# -- Path setup --------------------------------------------------------------

# If extensions (or modules to document with autodoc) are in another directory,
# add these directories to sys.path here. If the directory is relative to the
# documentation root, use os.path.abspath to make it absolute, like shown here.
#
import os
import re
import sys
import datetime
sys.path.insert(0, os.path.abspath('.'))
sys.path.insert(0, os.path.abspath('.../packages/pymodaq_utils/src'))
sys.path.insert(0, os.path.abspath('.../packages/pymodaq_data/src'))
sys.path.insert(0, os.path.abspath('.../packages/pymodaq_gui/src'))
sys.path.insert(0, os.path.abspath('.../packages/pymodaq/src'))


# -- Project information -----------------------------------------------------
# General information about the project.
project = u'PyMoDAQ'
year = datetime.datetime.now().year

copyright = u'%d, Weber Sébastien' % year

author = 'Weber Sebastien'

# 'releases' (changelog) settings
releases_issue_uri = "https://github.com/PyMoDAQ/PyMoDAQ/issues/%s"
releases_release_uri = "https://github.com/PyMoDAQ/PyMoDAQ/tree/%s"

sys.path.insert(0, os.path.abspath(os.path.join(os.getcwd(), '..')))
from pymodaq_utils.utils import get_version


# Get version info
#
# Branch-only name
version = get_version()
# The full human readable version, including alpha/beta/rc tags.
release = get_version()



# -- General configuration ---------------------------------------------------

# If your documentation needs a minimal Sphinx version, state it here.
#
# needs_sphinx = '1.0'

# Add any Sphinx extension module names here, as strings. They can be
# extensions coming with Sphinx (named 'sphinx.ext.*') or your custom
# ones.
extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.viewcode",
    "sphinx.ext.napoleon",
    "sphinx.ext.intersphinx",
    "sphinx_qt_documentation",
    "sphinx_design",
    "myst_parser",
    "sphinx_favicon",
    "sphinxcontrib.images",
    "sphinx_autodoc_typehints",
    'sphinx.ext.doctest',
    'sphinx.ext.coverage',
    'sphinx.ext.imgmath',
    'sphinx.ext.githubpages',
    'sphinx.ext.autosummary',
    'releases',
    'crate.sphinx.csv',
    'numpydoc',
    "sphinxcontrib.jquery",
    "sphinx_datatables",
    "sphinx.ext.graphviz",
    "sphinx_llms_txt",
]

# llms.txt: the curated index is _extra/llms.txt (copied to the root of the site, keep its links up to date, a test
# checks them); the extension writes llms-full.txt, the text of the pages, without the generated API pages.
html_extra_path = ["_extra"]
llms_txt_file = False
llms_txt_full_file = True
llms_txt_exclude = ["api/*", "changelogs*", "about", "lab_story*", "genindex", "py-modindex"]

graphviz_output_format = "svg"

qt_documentation = "PyQt6"

intersphinx_mapping = {
    'python': ('https://docs.python.org/3', None),
    'numpy': ('https://numpy.org/doc/stable/', None),
    'pyqtgraph': ('https://pyqtgraph.readthedocs.io/en/latest/', None),
}

# forward references and guarded imports (under TYPE_CHECKING, to avoid circular imports) that
# sphinx_autodoc_typehints cannot resolve: the annotations are still displayed
suppress_warnings = [
    'sphinx_autodoc_typehints.forward_reference',
    'sphinx_autodoc_typehints.guarded_import',
    'myst.header',  # headings of the help.md files included in the module pages start at H2
]

nitpick_ignore_regex = [
    ("py:class", r"re\.Pattern"),  # doesn't seem to be a good ref in python docs
]

napoleon_preprocess_types = True
napoleon_type_aliases = {
    "callable": ":class:`collections.abc.Callable`",
    "np.ndarray": ":class:`numpy.ndarray`",
    'array_like': ':term:`numpy:array_like`',
    'color_like': ':func:`pyqtgraph.mkColor`',
    # 'ColorMapSpecifier': ':class:`str`, (:class:`str`, :class:`str`), or :class:`~pyqtgraph.ColorMap`',
}


# -- Custom Pygments lexer -----------------------------------------------------
from sphinx.highlighting import lexers
from pseudo_json_lexer import PseudoJsonLexer

lexers['pseudojson'] = PseudoJsonLexer()

# -- Options for autodocumentation ---------------------------------------------
numfig = True

autodoc_member_order = "groupwise"
autoclass_content = "class"
autosummary_generate = []

autodoc_inherit_docstrings = False

numpydoc_show_inherited_class_members = False
numpydoc_class_members_toctree = False

napoleon_numpy_docstring = True
napoleon_include_init_with_doc = False
# render docstring "Attributes" sections as fields: as directives they duplicate the members documented by autodoc
napoleon_use_ivar = True
# same for "Methods" sections, rendered as a list instead of method directives
napoleon_custom_sections = [("Methods", "params_style")]

primary_domain = 'py'

# Add any paths that contain templates here, relative to this directory.
templates_path = ['_templates']

# The suffix(es) of source filenames.
# You can specify multiple suffix as a list of string:
#
# source_suffix = ['.rst', '.md']
source_suffix = '.rst'

# The master toctree document.
master_doc = 'index'

# The language for content autogenerated by Sphinx. Refer to documentation
# for a list of supported languages.
#
# This is also used if you do content translation via gettext catalogs.
# Usually you set "language" from the command line for these cases.
language = 'en'

# List of patterns, relative to source directory, that match files and
# directories to ignore when looking for source files.
# This pattern also affects html_static_path and html_extra_path .
exclude_patterns = ['_build', 'Thumbs.db', '.DS_Store']

# The name of the Pygments (syntax highlighting) style to use.
pygments_style = 'sphinx'

autodoc_inherit_docstrings = False
autodoc_mock_imports = [
    "matplotlib",
]


# -- Options for HTML output -------------------------------------------------

# The theme to use for HTML and HTML Help pages.  See the documentation for
# a list of builtin themes.
#
html_theme = 'pydata_sphinx_theme'

# Theme options are theme-specific and customize the look and feel of a theme
# further.  For a list of options available for each theme, see the
# documentation.
#
# Version switcher: every published version reads the same switcher.json, the one built from dev, so a new release
# branch only needs an entry added to docs/src/_static/switcher.json on dev. Local builds read their own copy.
# The entry is matched on the branch being built, not on the version name: on Read the Docs, "latest" builds the current
# release branch (5.3.x for instance) and has no entry of its own.
_docs_branch = os.environ.get('READTHEDOCS_GIT_IDENTIFIER', 'dev')
html_theme_options = {
    "logo": {
        # same image in both modes for now; swap in a real dark-mode variant later
        "image_light": "splash.png",
        "image_dark": "splash.png",
    },
    "navbar_start": ["navbar-logo", "version-switcher"],
    "switcher": {
        "json_url": ("https://pymodaq.cnrs.fr/en/dev/_static/switcher.json" if os.environ.get('READTHEDOCS')
                     else "_static/switcher.json"),
        "version_match": _docs_branch,
    },
    # six top-level sections: keep them all in the navbar instead of folding the last ones into "More"
    "header_links_before_dropdown": 6,
    "github_url": "https://github.com/PyMoDAQ/PyMoDAQ",
    "icon_links": [
        {
            "name": "Discord",
            "url": "https://discord.gg/mSrEwARwgm",
            "icon": "fa-brands fa-discord",
        },
    ],
}
# Add any paths that contain custom static files (such as style sheets) here,
# relative to this directory. They are copied after the builtin static files,
# so a file named "default.css" will overwrite the builtin "default.css".
html_static_path = ["_static"]
html_css_files = ["css/custom.css"]

# Custom sidebar templates, must be a dictionary that maps document names
# to template names.
#
# The default sidebars (for documents that don't match any pattern) are
# defined by theme itself.  Builtin themes are using these templates by
# default: ``['localtoc.html', 'relations.html', 'sourcelink.html',
# 'searchbox.html']``.
#
# html_sidebars = {}


# -- Options for HTMLHelp output ---------------------------------------------

# Output file base name for HTML help builder.
htmlhelp_basename = 'PyMoDAQ documentation'


# -- Options for LaTeX output ------------------------------------------------

latex_engine = 'pdflatex'

latex_elements = {
    'papersize': 'letterpaper',
    'pointsize': '10pt',
    'preamble': '',
    'figure_align': 'htbp',
}

# Grouping the document tree into LaTeX files. List of tuples
# (source start file, target name, title,
#  author, documentclass [howto, manual, or own class]).
latex_documents = [
    (master_doc, 'PyMoDAQ.tex', 'PyMoDAQ Documentation',
     'Weber Sebastien', 'manual'),
]


# -- Options for manual page output ------------------------------------------

# One entry per manual page. List of tuples
# (source start file, name, description, authors, manual section).
man_pages = [
    (master_doc, 'PyMoDAQ', 'PyMoDAQ Documentation',
     [author], 1),
]


# -- Options for Texinfo output ----------------------------------------------

# Grouping the document tree into Texinfo files. List of tuples
# (source start file, target name, title, author,
#  dir menu entry, description, category)
texinfo_documents = [
    (master_doc, 'PyMoDAQ', 'PyMoDAQ Documentation',
     author, 'PyMoDAQ', 'One line description of project.',
     'Miscellaneous'),
]


# -- Extension configuration -------------------------------------------------


# DATATABLES.NET option
datatables_options = {

}




def _guard_process_signature_handlers(app):
    """ Only let extensions process a signature when autodoc found one

    Some extensions return a signature for objects documented as attributes (with no signature found by autodoc): Qt
    Signals for sphinx_qt_documentation, Enum members whose value is a type for numpydoc... Sphinx >= 9 then fails with
    "list assignment index out of range" when storing it.
    """
    def guarded(handler):
        def process_signature(app, what, name, obj, options, signature, return_annotation):
            if signature is None:
                return None
            return handler(app, what, name, obj, options, signature, return_annotation)
        return process_signature

    for listener in list(app.events.listeners.get('autodoc-process-signature', [])):
        app.disconnect(listener.id)
        app.connect('autodoc-process-signature', guarded(listener.handler), priority=listener.priority)


def _strip_qt_signal_boilerplate_docstring(app, what, name, obj, options, lines):
    """ Clear the Qt binding's own generic Signal docstring instead of rendering it as RST

    A class attribute created with QtCore.Signal()/pyqtSignal() that has no docstring of its
    own falls back, via autodoc, to the Signal type's built-in docstring (e.g. "pyqtSignal(*types,
    name: str = ..., ...)"). Its unescaped '*types' breaks RST ("Inline emphasis start-string
    without end-string"). This isn't a PyMoDAQ docstring to fix - it's the Qt binding's - so we
    clear it here instead; a Signal attribute documented with its own docstring is unaffected.

    Checked against obj.__doc__ (the attribute's own, untouched docstring) rather than against
    `lines`: napoleon/numpydoc also listen on this same event and may run first, by then having
    already rewritten `lines` into something that no longer starts with "pyqtSignal(".
    """
    doc = getattr(obj, '__doc__', None) or ''
    if doc.startswith(("pyqtSignal(", "pyqtBoundSignal(", "Signal(")):
        del lines[:]


_seen_docstring_citations: set[str] = set()


def _dedupe_docstring_citations(app, what, name, obj, options, lines):
    """ Strip repeated citation definitions for an object autodoc processes more than once

    `autodoc-process-docstring` fires multiple times for the same method in some configurations
    (observed 3x here for one method, across different pages that each document it - once via
    the auto-generated API reference, once via a hand-curated page) even though each page only
    renders it once. Autodoc gives a citation "[label]_" a page-independent id derived from the
    object (e.g. "Rbb8ec97686e2-label"), and Sphinx's citation registry is project-wide rather
    than per-page, so every pass after the first re-defines the same id and is flagged as a
    genuine duplicate ("duplicate citation") even on an otherwise unrelated page. Only the first
    pass's ".. [label] ..." definitions are needed project-wide; later passes for the same `name`
    have theirs removed. The citation uses (e.g. "[label]_") are left untouched since that text
    isn't a target itself, and still resolves to the one definition that was kept.
    """
    if name in _seen_docstring_citations:
        kept = []
        dropping = False
        for line in lines:
            if re.match(r'^\s*\.\. \[[\w-]+\]\s', line):
                dropping = True
                continue
            if dropping and (not line.strip() or re.match(r'^\s+\S', line)):
                # blank line or an indented continuation of the citation body we just dropped
                if line.strip():
                    continue
            dropping = False
            kept.append(line)
        lines[:] = kept
    else:
        _seen_docstring_citations.add(name)


def setup(app):
    _guard_process_signature_handlers(app)
    app.connect('autodoc-process-docstring', _strip_qt_signal_boilerplate_docstring)
    app.connect('autodoc-process-docstring', _dedupe_docstring_citations)
