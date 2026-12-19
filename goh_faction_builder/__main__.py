try:
    from .cli import main
except ImportError:  # PyInstaller can execute this file without package context.
    from goh_faction_builder.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
