# Use an official lightweight Python image.
FROM python:3.10-slim

# Set the working directory in the container.
WORKDIR /app

# Copy the requirements file first to leverage Docker's layer caching.
COPY requirements.txt .

# Install Python dependencies.
RUN python3 -m pip install --no-cache-dir -r requirements.txt

# Copy the application source code.
COPY . /app

# Set the command to run when the container starts.
# Using -m ensures that Python treats it as a package.
CMD ["python3", "-m", "main"]