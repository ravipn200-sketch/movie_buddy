"""Windows compatibility shim for ChromaDB's hnswlib native extension.

On some Windows systems, chroma-hnswlib's compiled C++ SIMD code raises
an access violation during add_items. This module provides a pure-NumPy
drop-in replacement for hnswlib.Index with exact cosine / L2 / IP search,
preserving ChromaDB's PersistentClient, SQLite store, and metadata filtering.
"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any, Callable

import numpy as np


class NumpyHnswIndex:
    """Drop-in pure-NumPy replacement for hnswlib.Index."""

    file_handle_count = 1

    def __init__(self, space: str = "l2", dim: int = 384) -> None:
        self.space = space
        self.dim = dim
        self.max_elements = 1000
        self.persistence_location: Path | None = None
        self.is_persistent = False
        self._vectors: dict[int, np.ndarray] = {}
        self._deleted: set[int] = set()
        self._dirty = False

    def init_index(
        self,
        max_elements: int = 1000,
        ef_construction: int = 100,
        M: int = 16,
        is_persistent_index: bool = False,
        persistence_location: str | None = None,
        **_: Any,
    ) -> None:
        self.max_elements = max_elements
        self.is_persistent = is_persistent_index
        if persistence_location:
            self.persistence_location = Path(persistence_location)
            self.persistence_location.mkdir(parents=True, exist_ok=True)
        self._dirty = True

    def load_index(
        self,
        path: str,
        is_persistent_index: bool = False,
        max_elements: int = 1000,
        **_: Any,
    ) -> None:
        self.is_persistent = is_persistent_index
        self.max_elements = max_elements
        self.persistence_location = Path(path)
        npz_path = self.persistence_location / "numpy_hnsw.npz"
        if npz_path.is_file():
            data = np.load(npz_path, allow_pickle=False)
            labels = data["labels"].tolist()
            vecs = data["vectors"]
            deleted = set(data["deleted"].tolist())
            self._vectors = {int(lbl): vecs[i].astype(np.float32) for i, lbl in enumerate(labels)}
            self._deleted = deleted
        self._dirty = False

    def persist_dirty(self) -> None:
        if not self._dirty or self.persistence_location is None:
            return
        self.persistence_location.mkdir(parents=True, exist_ok=True)
        labels = np.array(list(self._vectors.keys()), dtype=np.int64)
        if len(labels) > 0:
            vectors = np.stack([self._vectors[int(lbl)] for lbl in labels]).astype(np.float32)
        else:
            vectors = np.zeros((0, self.dim), dtype=np.float32)
        deleted = np.array(sorted(self._deleted), dtype=np.int64)
        np.savez(self.persistence_location / "numpy_hnsw.npz", labels=labels, vectors=vectors, deleted=deleted)
        self._dirty = False

    def open_file_handles(self) -> None:
        pass

    def close_file_handles(self) -> None:
        self.persist_dirty()

    def set_ef(self, ef: int) -> None:
        pass

    def set_num_threads(self, num_threads: int) -> None:
        pass

    def get_max_elements(self) -> int:
        return self.max_elements

    def resize_index(self, new_size: int) -> None:
        self.max_elements = max(self.max_elements, new_size)

    def mark_deleted(self, label: int) -> None:
        self._deleted.add(int(label))
        self._dirty = True

    def add_items(self, data: Any, ids: Any, num_threads: int = -1, replace_deleted: bool = False) -> None:
        arr = np.asarray(data, dtype=np.float32)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        for idx, label in enumerate(ids):
            lbl = int(label)
            self._vectors[lbl] = arr[idx].copy()
            self._deleted.discard(lbl)
        self._dirty = True

    def get_items(self, ids: Any) -> list[list[float]]:
        return [self._vectors[int(lbl)].tolist() for lbl in ids]

    def knn_query(
        self,
        data: Any,
        k: int = 1,
        num_threads: int = -1,
        filter: Callable[[int], bool] | None = None,
    ) -> tuple[np.ndarray, np.ndarray]:
        queries = np.asarray(data, dtype=np.float32)
        if queries.ndim == 1:
            queries = queries.reshape(1, -1)

        candidate_labels = [
            lbl for lbl in self._vectors
            if lbl not in self._deleted and (filter is None or filter(lbl))
        ]
        if not candidate_labels:
            empty_l = np.zeros((len(queries), 0), dtype=np.int64)
            empty_d = np.zeros((len(queries), 0), dtype=np.float32)
            return empty_l, empty_d

        mat = np.stack([self._vectors[lbl] for lbl in candidate_labels]).astype(np.float32)
        lbl_arr = np.array(candidate_labels, dtype=np.int64)
        actual_k = min(k, len(candidate_labels))

        out_labels = np.zeros((len(queries), actual_k), dtype=np.int64)
        out_dists = np.zeros((len(queries), actual_k), dtype=np.float32)

        for qi, q in enumerate(queries):
            if self.space == "cosine":
                q_norm = q / (np.linalg.norm(q) + 1e-12)
                m_norms = mat / (np.linalg.norm(mat, axis=1, keepdims=True) + 1e-12)
                dists = 1.0 - (m_norms @ q_norm)
            elif self.space == "ip":
                dists = 1.0 - (mat @ q)
            else:  # l2
                diff = mat - q
                dists = np.sum(diff * diff, axis=1)

            top_idx = np.argsort(dists)[:actual_k]
            out_labels[qi] = lbl_arr[top_idx]
            out_dists[qi] = dists[top_idx]

        return out_labels, out_dists


_PATCHED = False


def patch_hnswlib_on_windows() -> None:
    """Replace hnswlib.Index with NumpyHnswIndex on Windows to prevent native crashes."""
    global _PATCHED
    if _PATCHED or sys.platform != "win32":
        return
    import hnswlib

    hnswlib.Index = NumpyHnswIndex
    _PATCHED = True
