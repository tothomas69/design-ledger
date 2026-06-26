"""Core domain package for DesignLedger.

This package is deliberately framework-agnostic. It must not import Streamlit,
FastAPI, or any UI framework. The UI layer depends on core; core never depends
on the UI. Keeping this boundary clean is what lets the front-end be swapped
(Streamlit now, FastAPI later) without touching domain logic.
"""
