#include <jni.h>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>
#include "sentencepiece_processor.h"

namespace {

void throw_java(JNIEnv* env, const char* detail) {
  jclass error = env->FindClass("java/lang/IllegalStateException");
  if (error != nullptr) env->ThrowNew(error, detail);
}

sentencepiece::SentencePieceProcessor* processor(jlong handle) {
  auto* value = reinterpret_cast<sentencepiece::SentencePieceProcessor*>(handle);
  if (value == nullptr) throw std::runtime_error("The SentencePiece session is closed");
  return value;
}

}  // namespace

extern "C" JNIEXPORT jlong JNICALL
Java_com_example_translate_NativeSentencePiece_createNative(JNIEnv* env, jobject, jstring path) {
  const char* path_bytes = env->GetStringUTFChars(path, nullptr);
  if (path_bytes == nullptr) return 0;
  std::string file;
  try {
    file.assign(path_bytes);
  } catch (const std::exception& error) {
    env->ReleaseStringUTFChars(path, path_bytes);
    throw_java(env, error.what());
    return 0;
  }
  env->ReleaseStringUTFChars(path, path_bytes);
  try {
    auto value = std::make_unique<sentencepiece::SentencePieceProcessor>();
    const auto status = value->Load(file);
    if (!status.ok()) throw std::runtime_error(status.ToString());
    return reinterpret_cast<jlong>(value.release());
  } catch (const std::exception& error) {
    throw_java(env, error.what());
    return 0;
  }
}

extern "C" JNIEXPORT jintArray JNICALL
Java_com_example_translate_NativeSentencePiece_encodeNative(JNIEnv* env, jobject, jlong handle, jbyteArray text) {
  try {
    const jsize size = env->GetArrayLength(text);
    std::string input(size, '\0');
    env->GetByteArrayRegion(text, 0, size, reinterpret_cast<jbyte*>(input.data()));
    if (env->ExceptionCheck()) return nullptr;
    std::vector<int> ids;
    const auto status = processor(handle)->Encode(input, &ids);
    if (!status.ok()) throw std::runtime_error(status.ToString());
    jintArray output = env->NewIntArray(static_cast<jsize>(ids.size()));
    if (output != nullptr && !ids.empty()) {
      env->SetIntArrayRegion(output, 0, static_cast<jsize>(ids.size()), ids.data());
    }
    return output;
  } catch (const std::exception& error) {
    throw_java(env, error.what());
    return nullptr;
  }
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_example_translate_NativeSentencePiece_decodeNative(JNIEnv* env, jobject, jlong handle, jintArray encoded) {
  try {
    const jsize size = env->GetArrayLength(encoded);
    std::vector<int> ids(size);
    if (size != 0) env->GetIntArrayRegion(encoded, 0, size, ids.data());
    if (env->ExceptionCheck()) return nullptr;
    std::string text;
    const auto status = processor(handle)->Decode(ids, &text);
    if (!status.ok()) throw std::runtime_error(status.ToString());
    jbyteArray output = env->NewByteArray(static_cast<jsize>(text.size()));
    if (output != nullptr && !text.empty()) {
      env->SetByteArrayRegion(output, 0, static_cast<jsize>(text.size()),
                             reinterpret_cast<const jbyte*>(text.data()));
    }
    return output;
  } catch (const std::exception& error) {
    throw_java(env, error.what());
    return nullptr;
  }
}

extern "C" JNIEXPORT jint JNICALL
Java_com_example_translate_NativeSentencePiece_endOfSentenceNative(JNIEnv* env, jobject, jlong handle) {
  try {
    return processor(handle)->eos_id();
  } catch (const std::exception& error) {
    throw_java(env, error.what());
    return -1;
  }
}

extern "C" JNIEXPORT void JNICALL
Java_com_example_translate_NativeSentencePiece_closeNative(JNIEnv*, jobject, jlong handle) {
  delete reinterpret_cast<sentencepiece::SentencePieceProcessor*>(handle);
}
