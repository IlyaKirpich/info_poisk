#include <iostream>
#include <string>
#include <vector>
#include <unordered_map>
#include <unordered_set>
#include <sstream>
#include <algorithm>
#include <chrono>
#include <iomanip>
#include <cctype>

#include <mongocxx/v_noabi/mongocxx/client.hpp>
#include <mongocxx/v_noabi/mongocxx/instance.hpp>
#include <mongocxx/v_noabi/mongocxx/uri.hpp>
#include <bsoncxx/builder/basic/document.hpp>
#include <bsoncxx/builder/basic/kvp.hpp>

using namespace std;
using namespace chrono;

using DocumentId = string;
using InvertedIndex = unordered_map<string, unordered_set<DocumentId>>;
using AllDocumentsSet = unordered_set<DocumentId>;

vector<string> tokenize(const string& text) {
    vector<string> tokens;
    string current;
    for (char c : text) {
        if (isalpha(c)) {
            current += tolower(c);
        } else {
            if (!current.empty()) {
                tokens.push_back(current);
                current.clear();
            }
        }
    }
    if (!current.empty()) {
        tokens.push_back(current);
    }
    return tokens;
}

const vector<string> ENGLISH_SUFFIXES = {
    "ing", "ed", "es", "s", "ly", "er", "est"
};

string stem(const string& word) {
    if (word.length() <= 3) {
        return word;
    }
    for (const auto& suffix : ENGLISH_SUFFIXES) {
        if (word.length() > suffix.length() + 2 &&
            word.compare(word.length() - suffix.length(), suffix.length(), suffix) == 0) {
            return word.substr(0, word.length() - suffix.length());
        }
    }
    return word;
}

unordered_set<DocumentId> intersectSets(const unordered_set<DocumentId>& a,
                                        const unordered_set<DocumentId>& b) {
    unordered_set<DocumentId> result;
    for (const auto& id : a) {
        if (b.find(id) != b.end()) {
            result.insert(id);
        }
    }
    return result;
}

unordered_set<DocumentId> unionSets(const unordered_set<DocumentId>& a,
                                    const unordered_set<DocumentId>& b) {
    unordered_set<DocumentId> result = a;
    result.insert(b.begin(), b.end());
    return result;
}

unordered_set<DocumentId> booleanSearch(const string& query,
                                         const InvertedIndex& index,
                                         const AllDocumentsSet& allDocs) {
    vector<string> tokens = tokenize(query);
    unordered_set<DocumentId> currentResult;
    bool firstTermProcessed = false;
    string currentOperator = "and";

    for (const auto& token : tokens) {
        if (token == "and" || token == "or" || token == "not") {
            currentOperator = token;
            continue;
        }

        string stemmed = stem(token);
        auto it = index.find(stemmed);
        unordered_set<DocumentId> termDocs = (it != index.end()) ? it->second : unordered_set<DocumentId>();

        if (!firstTermProcessed) {
            if (currentOperator == "not") {
                currentResult = allDocs;
                for (const auto& d : termDocs) {
                    currentResult.erase(d);
                }
            } else {
                currentResult = termDocs;
            }
            firstTermProcessed = true;
            currentOperator = "and";
            continue;
        }

        if (currentOperator == "and") {
            currentResult = intersectSets(currentResult, termDocs);
        } else if (currentOperator == "or") {
            currentResult = unionSets(currentResult, termDocs);
        } else if (currentOperator == "not") {
            for (const auto& d : termDocs) {
                currentResult.erase(d);
            }
        }
        currentOperator = "and";
    }

    return currentResult;
}

struct IndexStats {
    size_t documentCount = 0;
    size_t totalBytes = 0;
    size_t totalTokens = 0;
    size_t totalChars = 0;
    double indexingTimeSec = 0.0;
    unordered_map<string, size_t> termFrequencies;
    InvertedIndex invertedIndex;
    AllDocumentsSet allDocuments;
};

IndexStats buildIndex(mongocxx::collection& collection) {
    IndexStats stats;
    auto cursor = collection.find({});
    auto start = high_resolution_clock::now();

    for (auto&& doc : cursor) {
        DocumentId docId = doc["_id"].get_oid().value.to_string();
        stats.allDocuments.insert(docId);

        string text = doc["clean_text"].get_string().value;
        stats.totalBytes += text.size();

        vector<string> tokens = tokenize(text);
        for (const auto& token : tokens) {
            string stemmed = stem(token);
            stats.invertedIndex[stemmed].insert(docId);
            stats.termFrequencies[stemmed]++;
            stats.totalTokens++;
            stats.totalChars += token.length();
        }
        stats.documentCount++;
    }

    auto end = high_resolution_clock::now();
    stats.indexingTimeSec = duration<double>(end - start).count();
    return stats;
}

void printStatistics(const IndexStats& stats) {
    cout << "\n========== СТАТИСТИКА ИНДЕКСАЦИИ ==========\n";
    cout << "Количество документов: " << stats.documentCount << "\n";
    cout << "Общий объём текста: " << fixed << setprecision(2)
         << stats.totalBytes / 1024.0 << " КБ\n";
    cout << "Общее количество токенов: " << stats.totalTokens << "\n";
    cout << "Средняя длина токена: "
         << (stats.totalTokens > 0 ? static_cast<double>(stats.totalChars) / stats.totalTokens : 0.0)
         << " симв.\n";
    cout << "Время индексации: " << stats.indexingTimeSec << " сек.\n";
    cout << "Скорость обработки: "
         << (stats.indexingTimeSec > 0 ? (stats.totalBytes / 1024.0) / stats.indexingTimeSec : 0.0)
         << " КБ/сек.\n";

    vector<size_t> frequencies;
    for (const auto& pair : stats.termFrequencies) {
        frequencies.push_back(pair.second);
    }
    sort(frequencies.rbegin(), frequencies.rend());

    cout << "\nТоп-10 глобальных частот термов (ранг | частота):\n";
    for (size_t i = 0; i < min(size_t(10), frequencies.size()); ++i) {
        cout << i + 1 << " | " << frequencies[i] << "\n";
    }
    cout << "============================================\n\n";
}

void runSearchLoop(mongocxx::collection& collection,
                   const InvertedIndex& index,
                   const AllDocumentsSet& allDocs) {
    cout << "Введите булев запрос (поддерживаются AND, OR, NOT).\n";
    cout << "Пример: king AND queen OR not pawn\n";
    cout << "Для выхода введите 'exit'.\n";

    while (true) {
        cout << "\n> ";
        string line;
        getline(cin, line);
        if (line == "exit") break;
        if (line.empty()) continue;

        auto foundDocs = booleanSearch(line, index, allDocs);

        cout << "Найдено документов: " << foundDocs.size() << "\n";
        if (foundDocs.empty()) continue;

        for (const auto& docId : foundDocs) {
            auto doc = collection.find_one(
                bsoncxx::builder::basic::make_document(
                    bsoncxx::builder::basic::kvp("_id", bsoncxx::oid{docId})
                )
            );
            if (doc) {
                string url = doc->view()["url"].get_string().value;
                cout << "  - " << url << "\n";
            }
        }
    }
}

int main() {
    try {
        mongocxx::instance instance{};
        mongocxx::client client{ mongocxx::uri{"mongodb://localhost:27017"} };
        auto db = client["chess_archive"];
        auto collection = db["parsed_pages"];

        cout << "Построение индекса...\n";
        IndexStats stats = buildIndex(collection);

        printStatistics(stats);

        runSearchLoop(collection, stats.invertedIndex, stats.allDocuments);

    } catch (const exception& ex) {
        cerr << "Ошибка: " << ex.what() << endl;
        return 1;
    }

    return 0;
}