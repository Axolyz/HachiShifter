#pragma once
#include <juce_data_structures/juce_data_structures.h>
#include <juce_cryptography/juce_cryptography.h>
#include <mutex>
#include <set>

namespace hachi::projectio
{
class FileLock
{
public:
    FileLock(const char* prefix, const juce::File& file)
        : name(prefix + juce::SHA256(file.getFullPathName().toLowerCase().toUTF8()).toHexString()), lock(name)
    {
        const std::scoped_lock guard(mutex);
        // POSIX record locks belong to the process, so a second lock object
        // in this process also needs to respect the first object's lease.
        if (!heldNames.contains(name) && lock.enter(0))
        {
            heldNames.insert(name);
            acquired = true;
        }
    }

    ~FileLock()
    {
        if (!acquired) return;
        const std::scoped_lock guard(mutex);
        lock.exit();
        heldNames.erase(name);
    }

    [[nodiscard]] bool isAcquired() const { return acquired; }

private:
    inline static std::mutex mutex;
    inline static std::set<juce::String> heldNames;
    juce::String name;
    juce::InterProcessLock lock;
    bool acquired = false;
};

// JUCE can return a partially parsed root on truncated input. Re-encoding must
// exactly match before a file is accepted or rotated over the previous backup.
inline juce::ValueTree validatedTree(const juce::MemoryBlock& bytes)
{
    const auto tree=juce::ValueTree::readFromData(bytes.getData(),bytes.getSize());
    if (!tree.hasType("HachiShifterProject")) return {};
    juce::MemoryOutputStream encoded;
    tree.writeToStream(encoded);
    return encoded.getMemoryBlock()==bytes ? tree : juce::ValueTree{};
}
inline juce::File backupFile(const juce::File& file)
{
    return file.getSiblingFile(file.getFileNameWithoutExtension() + ".backup" + file.getFileExtension());
}
// Write/flush/read back before any replacement. All temporary files are siblings,
// so JUCE's platform replacement never crosses volumes.
inline bool stage(const juce::File& file, const juce::MemoryBlock& bytes, juce::String& error)
{
    auto out = file.createOutputStream();
    if (!out) { error = "Could not create temporary project: " + file.getFullPathName(); return false; }
    const auto seek = out->setPosition(0);
    const auto truncate = out->truncate();
    const auto written = seek && truncate.wasOk() && out->write(bytes.getData(), bytes.getSize());
    out->flush();
    const auto status = out->getStatus();
    out.reset();
    if (!written || status.failed()) { error = "Project write failed: " + status.getErrorMessage(); return false; }
    juce::MemoryBlock actual;
    if (!file.loadFileAsData(actual) || actual != bytes)
    { error = "Project verification failed: " + file.getFullPathName(); return false; }
    return true;
}
inline bool save(const juce::File& file, const juce::MemoryBlock& bytes,
                 juce::String& error, bool keepBackup)
{
    error.clear();
    if (!validatedTree(bytes).isValid())
    { error = "Invalid project data; original file was not changed."; return false; }
    const FileLock lock("HachiShifter-project-save-", file);
    if (!lock.isAcquired()) { error = "This project is already being saved."; return false; }
    juce::TemporaryFile temporary(file);
    if (!stage(temporary.getFile(), bytes, error)) return false;
    if (keepBackup && file.existsAsFile())
    {
        juce::MemoryBlock previous;
        if (!file.loadFileAsData(previous))
        { error = "Could not read previous project for backup."; return false; }
        // Never rotate a corrupt current file over the last known backup.
        if (!validatedTree(previous).isValid())
        { error = "Existing project is invalid; use Save As to preserve it and its backup."; return false; }
        juce::TemporaryFile backup(backupFile(file));
        if (!stage(backup.getFile(), previous, error)) return false;
        if (!backup.overwriteTargetFileWithTemporary())
        { error = "Could not replace project backup; original project was not changed."; return false; }
    }
    if ((file.existsAsFile() && !file.hasWriteAccess()) || !temporary.overwriteTargetFileWithTemporary())
    { error = "Could not replace project: " + file.getFullPathName() + ". Original file and backup were retained."; return false; }
    return true;
}
}
