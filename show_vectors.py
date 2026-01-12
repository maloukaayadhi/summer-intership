import faiss
import numpy as np

# Load the FAISS index
index = faiss.read_index("embeddings/index.faiss")

print(f"Number of vectors: {index.ntotal}")
print(f"Vector dimension: {index.d}")

# Get all vectors using reconstruct_n
vectors = np.zeros((index.ntotal, index.d), dtype=np.float32)
index.reconstruct_n(0, index.ntotal, vectors)

# Print the first 3 vectors
for i in range(min(3, index.ntotal)):
    print(f"Vector {i}: {vectors[i]}")