import * as crypto from 'crypto';
import * as fs from 'fs';

/**
 * File Helper Utilities
 * Provides common file operations and utilities for test files
 */

type FileEncoding = BufferEncoding;

/**
 * Generates a unique GUID (UUID v4)
 * @returns A unique identifier string in UUID v4 format
 */
export const generateGuid = (): string => {
  return crypto.randomUUID();
};

/**
 * Checks if a file exists at the specified path
 * @param filePath - The path to the file to check
 * @returns true if the file exists, false otherwise
 */
export const fileExists = (filePath: string): boolean => {
  try {
    return fs.existsSync(filePath) && fs.statSync(filePath).isFile();
  } catch {
    return false;
  }
};

/**
 * Gets the size of a file in bytes
 * @param filePath - The path to the file
 * @returns The file size in bytes, or 0 if the file doesn't exist
 */
export const getFileSize = (filePath: string): number => {
  try {
    if (fileExists(filePath)) {
      const stats = fs.statSync(filePath);
      return stats.size;
    }
    return 0;
  } catch {
    return 0;
  }
};

/**
 * Reads file content as a string
 * @param filePath - The path to the file
 * @param encoding - The encoding to use (default: 'utf-8')
 * @returns The file content as a string
 */
export const readFileContent = (filePath: string, encoding: FileEncoding = 'utf-8'): string => {
  return fs.readFileSync(filePath, encoding);
};

/**
 * Writes content to a file
 * @param filePath - The path to the file
 * @param content - The content to write
 * @param encoding - The encoding to use (default: 'utf-8')
 */
export const writeFileContent = (
  filePath: string,
  content: string,
  encoding: FileEncoding = 'utf-8'
): void => {
  fs.writeFileSync(filePath, content, encoding);
};

/**
 * Creates a directory if it doesn't exist
 * @param dirPath - The path to the directory
 */
export const ensureDirectoryExists = (dirPath: string): void => {
  if (!fs.existsSync(dirPath)) {
    fs.mkdirSync(dirPath, { recursive: true });
  }
};

/**
 * Deletes a file if it exists
 * @param filePath - The path to the file to delete
 */
export const deleteFile = (filePath: string): void => {
  if (fileExists(filePath)) {
    fs.unlinkSync(filePath);
  }
};
